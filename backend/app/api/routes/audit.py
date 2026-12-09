"""Audit log query, verification, and dashboard summary routes."""

import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.share import DocumentShare
from app.models.user import User
from app.schemas.audit import AuditLogOut, AuditVerificationOut, DashboardSummaryOut
from app.services.audit_service import verify_full_audit_chain

router = APIRouter(tags=["Audit & Dashboard"])


def _serialize_audit_entries(db: Session, rows: list[AuditLog]) -> list[AuditLogOut]:
    if not rows:
        return []

    user_ids = {r.actor_id for r in rows if r.actor_id} | {
        r.target_user_id for r in rows if r.target_user_id
    }
    doc_ids = {r.document_id for r in rows if r.document_id}

    users_map = (
        {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}
        if user_ids
        else {}
    )
    docs_map = (
        {d.id: d for d in db.query(Document).filter(Document.id.in_(doc_ids)).all()}
        if doc_ids
        else {}
    )

    result = []
    for row in rows:
        actor = users_map.get(row.actor_id) if row.actor_id else None
        target = users_map.get(row.target_user_id) if row.target_user_id else None
        doc = docs_map.get(row.document_id) if row.document_id else None
        result.append(
            AuditLogOut(
                id=row.id,
                actor_id=row.actor_id,
                actor_email=actor.email if actor else None,
                actor_name=actor.name if actor else None,
                action=row.action,
                document_id=row.document_id,
                document_filename=doc.original_filename if doc else None,
                target_user_id=row.target_user_id,
                target_user_email=target.email if target else None,
                target_user_name=target.name if target else None,
                timestamp=row.timestamp,
                metadata=row.metadata_json,
                previous_hash=row.previous_hash,
                entry_hash=row.entry_hash,
            )
        )
    return result


@router.get("/audit/logs", response_model=list[AuditLogOut])
def get_audit_logs(
    action: str | None = Query(default=None),
    document_id: uuid.UUID | None = Query(default=None),
    scope: str = Query(default="mine"),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Return audit logs strictly scoped by role and ownership:
    - Admins with scope=all see all audit records.
    - Owners see all audit events on documents they own (including recipient actions)
      plus their own non-document auth events.
    - Ordinary recipients never see another owner's document audit history.
    """
    query = db.query(AuditLog)

    if current_user.role == "admin" and scope == "all":
        pass
    else:
        owned_doc_ids = db.query(Document.id).filter(Document.owner_id == current_user.id)
        query = query.filter(
            or_(
                AuditLog.document_id.in_(owned_doc_ids),
                and_(AuditLog.actor_id == current_user.id, AuditLog.document_id.is_(None)),
            )
        )

    if action:
        query = query.filter(AuditLog.action == action.strip().upper())
    if document_id:
        query = query.filter(AuditLog.document_id == document_id)

    rows = query.order_by(AuditLog.id.desc()).limit(limit).all()
    return _serialize_audit_entries(db, rows)


@router.get("/audit/verify", response_model=AuditVerificationOut)
def verify_audit_chain_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify the cryptographic SHA-256 hash chain across all append-only audit logs."""
    # Any authenticated owner or admin can inspect verification integrity status
    _ = current_user
    report = verify_full_audit_chain(db)
    return AuditVerificationOut(**report)


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return user-scoped dashboard metrics and recent activities."""
    owned_count = (
        db.query(Document)
        .filter(Document.owner_id == current_user.id, Document.is_deleted.is_(False))
        .count()
    )

    shared_by_me_count = (
        db.query(DocumentShare.document_id)
        .join(Document, DocumentShare.document_id == Document.id)
        .filter(
            Document.owner_id == current_user.id,
            Document.is_deleted.is_(False),
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
        )
        .distinct()
        .count()
    )

    shared_with_me_count = (
        db.query(DocumentShare)
        .join(Document, DocumentShare.document_id == Document.id)
        .filter(
            DocumentShare.recipient_id == current_user.id,
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
            Document.is_deleted.is_(False),
        )
        .count()
    )

    owned_doc_ids = db.query(Document.id).filter(Document.owner_id == current_user.id)
    recent_rows = (
        db.query(AuditLog)
        .filter(
            or_(
                AuditLog.document_id.in_(owned_doc_ids),
                AuditLog.actor_id == current_user.id,
            )
        )
        .order_by(AuditLog.id.desc())
        .limit(10)
        .all()
    )

    return DashboardSummaryOut(
        owned_documents_count=owned_count,
        shared_by_me_count=shared_by_me_count,
        shared_with_me_count=shared_with_me_count,
        recent_activities=_serialize_audit_entries(db, recent_rows),
    )
