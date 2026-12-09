"""Tamper-evident hash-chained audit logging and verification service."""

import hashlib
import json
import threading
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

GENESIS_HASH = "0" * 64

REQUIRED_AUDIT_ACTIONS = {
    "REGISTER",
    "LOGIN",
    "LOGIN_FAILED",
    "LOGOUT",
    "UPLOAD",
    "SHARE",
    "REVOKE",
    "VIEW",
    "DOWNLOAD",
    "DELETE",
    "ADMIN_ACTION",
}

# Serializes chain reads/appends for SQLite in-process concurrency.
# On PostgreSQL, pg_advisory_xact_lock serializes across all workers/processes.
_sqlite_chain_lock = threading.Lock()


def normalize_utc_iso(ts: datetime) -> str:
    """Format a datetime deterministically in UTC ISO-8601 format."""
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    return ts.isoformat()


def canonicalize_audit_data(
    *,
    actor_id: uuid.UUID | str | None,
    action: str,
    document_id: uuid.UUID | str | None,
    target_user_id: uuid.UUID | str | None,
    timestamp: datetime,
    metadata: dict[str, Any] | None,
    previous_hash: str,
) -> str:
    """Produce a deterministic JSON string representing an audit event and its chain link."""
    payload = {
        "actor_id": str(actor_id) if actor_id is not None else None,
        "action": action,
        "document_id": str(document_id) if document_id is not None else None,
        "target_user_id": str(target_user_id) if target_user_id is not None else None,
        "timestamp": normalize_utc_iso(timestamp),
        "metadata": metadata or {},
        "previous_hash": previous_hash,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_entry_hash(
    *,
    actor_id: uuid.UUID | str | None,
    action: str,
    document_id: uuid.UUID | str | None,
    target_user_id: uuid.UUID | str | None,
    timestamp: datetime,
    metadata: dict[str, Any] | None,
    previous_hash: str,
) -> str:
    """Calculate the SHA-256 hash of a canonicalized audit record."""
    canonical = canonicalize_audit_data(
        actor_id=actor_id,
        action=action,
        document_id=document_id,
        target_user_id=target_user_id,
        timestamp=timestamp,
        metadata=metadata,
        previous_hash=previous_hash,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    document_id: uuid.UUID | None = None,
    target_user_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    timestamp: datetime | None = None,
) -> AuditLog:
    """
    Append exactly one hash-chained audit entry within the active DB transaction.
    Never modifies existing audit entries.
    """
    if action not in REQUIRED_AUDIT_ACTIONS:
        raise ValueError(f"Unsupported audit action: {action}")

    event_time = timestamp or datetime.now(timezone.utc)
    if event_time.tzinfo is None:
        event_time = event_time.replace(tzinfo=timezone.utc)
    else:
        event_time = event_time.astimezone(timezone.utc)

    clean_metadata = metadata or {}
    dialect = db.bind.dialect.name if db.bind is not None else ""

    def _insert_chained() -> AuditLog:
        if dialect == "postgresql":
            # Transaction-scoped advisory lock serializes audit chain appends across workers
            db.execute(text("SELECT pg_advisory_xact_lock(948271635)"))

        last_entry = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
        prev_hash = last_entry.entry_hash if last_entry is not None else GENESIS_HASH

        entry_hash = compute_entry_hash(
            actor_id=actor_id,
            action=action,
            document_id=document_id,
            target_user_id=target_user_id,
            timestamp=event_time,
            metadata=clean_metadata,
            previous_hash=prev_hash,
        )

        entry = AuditLog(
            actor_id=actor_id,
            action=action,
            document_id=document_id,
            target_user_id=target_user_id,
            timestamp=event_time,
            metadata_json=clean_metadata,
            previous_hash=prev_hash,
            entry_hash=entry_hash,
        )
        db.add(entry)
        db.flush()
        return entry

    if dialect == "sqlite":
        with _sqlite_chain_lock:
            return _insert_chained()
    return _insert_chained()


def verify_audit_entries(entries: Sequence[AuditLog | dict[str, Any]]) -> dict[str, Any]:
    """
    Verify the hash chain over an ordered sequence of AuditLog ORM objects or dicts.
    Returns verification status and the first broken entry ID if tampering is detected.
    """
    expected_prev_hash = GENESIS_HASH
    verified_count = 0

    for item in entries:
        if isinstance(item, dict):
            entry_id = item.get("id")
            actor_id = item.get("actor_id")
            action = item.get("action")
            document_id = item.get("document_id")
            target_user_id = item.get("target_user_id")
            ts = item.get("timestamp")
            metadata = item.get("metadata") if "metadata" in item else item.get("metadata_json")
            prev_hash = item.get("previous_hash")
            recorded_hash = item.get("entry_hash")
        else:
            entry_id = item.id
            actor_id = item.actor_id
            action = item.action
            document_id = item.document_id
            target_user_id = item.target_user_id
            ts = item.timestamp
            metadata = item.metadata_json
            prev_hash = item.previous_hash
            recorded_hash = item.entry_hash

        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)

        if prev_hash != expected_prev_hash:
            return {
                "valid": False,
                "total_entries": len(entries),
                "verified_entries": verified_count,
                "broken_entry_id": entry_id,
                "reason": "previous_hash_mismatch",
            }

        expected_hash = compute_entry_hash(
            actor_id=actor_id,
            action=action,
            document_id=document_id,
            target_user_id=target_user_id,
            timestamp=ts,
            metadata=metadata,
            previous_hash=prev_hash,
        )

        if recorded_hash != expected_hash:
            return {
                "valid": False,
                "total_entries": len(entries),
                "verified_entries": verified_count,
                "broken_entry_id": entry_id,
                "reason": "entry_hash_mismatch",
            }

        expected_prev_hash = recorded_hash
        verified_count += 1

    return {
        "valid": True,
        "total_entries": len(entries),
        "verified_entries": verified_count,
        "broken_entry_id": None,
        "reason": None,
    }


def verify_full_audit_chain(db: Session) -> dict[str, Any]:
    """Load the entire audit log in ID order and verify its cryptographic hash chain."""
    entries = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    return verify_audit_entries(entries)
