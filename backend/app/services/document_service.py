"""Business logic for private document upload, sharing, access control, revocation, and deletion."""

import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.document import Document
from app.models.share import DocumentShare
from app.models.user import User
from app.security.file_validation import (
    FileValidationError,
    detect_and_validate_content,
    sanitize_filename,
)
from app.services.audit_service import record_audit_event
from app.services.storage_service import StorageError, StorageService


def _get_active_document_or_404(db: Session, document_id: uuid.UUID) -> Document:
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.is_deleted.is_(False))
        .first()
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


def _require_owner_or_admin(doc: Document, user: User) -> None:
    if doc.owner_id != user.id and user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner or an authorized administrator can perform this action.",
        )


def upload_document(
    db: Session,
    *,
    owner: User,
    raw_filename: str | None,
    content: bytes,
    settings: Settings | None = None,
    storage: StorageService | None = None,
) -> Document:
    """Validate content, upload to private storage, save metadata, and log UPLOAD atomically."""
    cfg = settings or get_settings()
    store = storage or StorageService(cfg)

    try:
        verified_mime = detect_and_validate_content(content, raw_filename, cfg.MAX_UPLOAD_BYTES)
    except FileValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    clean_filename = sanitize_filename(raw_filename)
    storage_path = store.generate_storage_path(owner.id)

    try:
        store.upload_bytes(storage_path, content, verified_mime)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to store document securely.",
        ) from exc

    now = datetime.now(timezone.utc)
    doc = Document(
        owner_id=owner.id,
        original_filename=clean_filename,
        storage_path=storage_path,
        mime_type=verified_mime,
        file_size=len(content),
        is_deleted=False,
        created_at=now,
        updated_at=now,
    )

    try:
        db.add(doc)
        db.flush()
        record_audit_event(
            db,
            actor_id=owner.id,
            action="UPLOAD",
            document_id=doc.id,
            metadata={
                "filename": clean_filename,
                "mime_type": verified_mime,
                "file_size": len(content),
            },
        )
        db.commit()
        db.refresh(doc)
        return doc
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        # Prevent orphaned objects in private storage on DB failure
        try:
            store.delete_object(storage_path)
        except Exception:  # noqa: BLE001
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save document metadata.",
        ) from exc


def list_owned_documents(db: Session, owner_id: uuid.UUID) -> list[dict]:
    """List non-deleted documents owned by the user with active share counts."""
    docs = (
        db.query(Document)
        .filter(Document.owner_id == owner_id, Document.is_deleted.is_(False))
        .order_by(Document.created_at.desc())
        .all()
    )
    if not docs:
        return []

    doc_ids = [d.id for d in docs]
    counts = dict(
        db.query(DocumentShare.document_id, func.count(DocumentShare.id))
        .filter(
            DocumentShare.document_id.in_(doc_ids),
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
        )
        .group_by(DocumentShare.document_id)
        .all()
    )

    results = []
    for doc in docs:
        count = int(counts.get(doc.id, 0))
        results.append(
            {
                "id": doc.id,
                "owner_id": doc.owner_id,
                "original_filename": doc.original_filename,
                "mime_type": doc.mime_type,
                "file_size": doc.file_size,
                "created_at": doc.created_at,
                "updated_at": doc.updated_at,
                "recipient_count": count,
                "is_shared": count > 0,
            }
        )
    return results


def list_shared_with_user(db: Session, recipient_id: uuid.UUID) -> list[dict]:
    """List active documents currently shared with the authenticated user."""
    rows = (
        db.query(DocumentShare, Document, User)
        .join(Document, DocumentShare.document_id == Document.id)
        .join(User, Document.owner_id == User.id)
        .filter(
            DocumentShare.recipient_id == recipient_id,
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
            Document.is_deleted.is_(False),
        )
        .order_by(DocumentShare.created_at.desc())
        .all()
    )
    return [
        {
            "id": doc.id,
            "original_filename": doc.original_filename,
            "mime_type": doc.mime_type,
            "file_size": doc.file_size,
            "owner_id": owner.id,
            "owner_name": owner.name,
            "owner_email": owner.email,
            "permission": share.permission,
            "shared_at": share.created_at,
        }
        for share, doc, owner in rows
    ]


def get_document_detail(
    db: Session,
    *,
    document_id: uuid.UUID,
    current_user: User,
) -> dict:
    """Return metadata for a document only if the user is owner or active recipient."""
    doc, permission, is_owner = authorize_document_access(
        db,
        document_id=document_id,
        current_user=current_user,
        required_permission="view",
    )
    owner = db.query(User).filter(User.id == doc.owner_id).first()
    return {
        "id": doc.id,
        "original_filename": doc.original_filename,
        "mime_type": doc.mime_type,
        "file_size": doc.file_size,
        "owner_id": doc.owner_id,
        "owner_name": owner.name if owner else "Unknown",
        "owner_email": owner.email if owner else "",
        "is_owner": is_owner,
        "permission": permission,
        "created_at": doc.created_at,
        "updated_at": doc.updated_at,
    }


def list_document_shares(
    db: Session,
    *,
    document_id: uuid.UUID,
    current_user: User,
) -> list[dict]:
    """List active and revoked shares for a document (owner or admin only)."""
    doc = _get_active_document_or_404(db, document_id)
    _require_owner_or_admin(doc, current_user)

    rows = (
        db.query(DocumentShare, User)
        .join(User, DocumentShare.recipient_id == User.id)
        .filter(DocumentShare.document_id == doc.id)
        .order_by(DocumentShare.is_active.desc(), DocumentShare.created_at.desc())
        .all()
    )
    return [
        {
            "id": share.id,
            "document_id": share.document_id,
            "owner_id": share.owner_id,
            "recipient_id": share.recipient_id,
            "recipient_name": recipient.name,
            "recipient_email": recipient.email,
            "permission": share.permission,
            "is_active": share.is_active,
            "created_at": share.created_at,
            "revoked_at": share.revoked_at,
        }
        for share, recipient in rows
    ]


def share_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: User,
    recipient_email: str,
    permission: str,
) -> dict:
    """Grant or update VIEW/DOWNLOAD access for a registered user (owner/admin only)."""
    doc = _get_active_document_or_404(db, document_id)
    _require_owner_or_admin(doc, actor)

    normalized_email = recipient_email.strip().lower()
    recipient = (
        db.query(User)
        .filter(User.email == normalized_email, User.is_active.is_(True))
        .first()
    )
    if recipient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recipient account not found or inactive.",
        )

    if recipient.id == doc.owner_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot share a document with its owner.",
        )

    existing_active = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.document_id == doc.id,
            DocumentShare.recipient_id == recipient.id,
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
        )
        .first()
    )

    if existing_active is not None:
        if existing_active.permission == permission:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active share with this permission already exists for this recipient.",
            )
        old_permission = existing_active.permission
        existing_active.permission = permission
        record_audit_event(
            db,
            actor_id=actor.id,
            action="SHARE",
            document_id=doc.id,
            target_user_id=recipient.id,
            metadata={
                "permission": permission,
                "previous_permission": old_permission,
                "permission_updated": True,
            },
        )
        db.commit()
        db.refresh(existing_active)
        return {
            "id": existing_active.id,
            "document_id": existing_active.document_id,
            "owner_id": existing_active.owner_id,
            "recipient_id": existing_active.recipient_id,
            "recipient_name": recipient.name,
            "recipient_email": recipient.email,
            "permission": existing_active.permission,
            "is_active": existing_active.is_active,
            "created_at": existing_active.created_at,
            "revoked_at": existing_active.revoked_at,
        }

    share = DocumentShare(
        document_id=doc.id,
        owner_id=doc.owner_id,
        recipient_id=recipient.id,
        permission=permission,
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(share)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent share conflict; an active share already exists.",
        ) from exc

    record_audit_event(
        db,
        actor_id=actor.id,
        action="SHARE",
        document_id=doc.id,
        target_user_id=recipient.id,
        metadata={"permission": permission, "permission_updated": False},
    )
    db.commit()
    db.refresh(share)

    return {
        "id": share.id,
        "document_id": share.document_id,
        "owner_id": share.owner_id,
        "recipient_id": share.recipient_id,
        "recipient_name": recipient.name,
        "recipient_email": recipient.email,
        "permission": share.permission,
        "is_active": share.is_active,
        "created_at": share.created_at,
        "revoked_at": share.revoked_at,
    }


def update_share_permission(
    db: Session,
    *,
    document_id: uuid.UUID,
    share_id: uuid.UUID,
    actor: User,
    permission: str,
) -> dict:
    """Update an active share's permission (owner/admin only) and log SHARE."""
    doc = _get_active_document_or_404(db, document_id)
    _require_owner_or_admin(doc, actor)

    share = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.id == share_id,
            DocumentShare.document_id == doc.id,
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
        )
        .first()
    )
    if share is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active share record not found.",
        )

    recipient = db.query(User).filter(User.id == share.recipient_id).first()
    if share.permission != permission:
        old_permission = share.permission
        share.permission = permission
        record_audit_event(
            db,
            actor_id=actor.id,
            action="SHARE",
            document_id=doc.id,
            target_user_id=share.recipient_id,
            metadata={
                "permission": permission,
                "previous_permission": old_permission,
                "permission_updated": True,
            },
        )
        db.commit()
        db.refresh(share)

    return {
        "id": share.id,
        "document_id": share.document_id,
        "owner_id": share.owner_id,
        "recipient_id": share.recipient_id,
        "recipient_name": recipient.name if recipient else "Unknown",
        "recipient_email": recipient.email if recipient else "",
        "permission": share.permission,
        "is_active": share.is_active,
        "created_at": share.created_at,
        "revoked_at": share.revoked_at,
    }


def revoke_share(
    db: Session,
    *,
    document_id: uuid.UUID,
    share_id: uuid.UUID,
    actor: User,
) -> dict:
    """Immediately revoke an active share atomically and record one REVOKE audit event."""
    doc = _get_active_document_or_404(db, document_id)
    _require_owner_or_admin(doc, actor)

    share = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.id == share_id,
            DocumentShare.document_id == doc.id,
        )
        .first()
    )
    if share is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Share record not found.",
        )

    now = datetime.now(timezone.utc)
    result = db.execute(
        update(DocumentShare)
        .where(
            DocumentShare.id == share_id,
            DocumentShare.document_id == doc.id,
            DocumentShare.is_active.is_(True),
        )
        .values(is_active=False, revoked_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Share has already been revoked.",
        )

    record_audit_event(
        db,
        actor_id=actor.id,
        action="REVOKE",
        document_id=doc.id,
        target_user_id=share.recipient_id,
        metadata={"share_id": str(share.id), "previous_permission": share.permission},
    )
    db.commit()
    db.refresh(share)

    recipient = db.query(User).filter(User.id == share.recipient_id).first()
    return {
        "id": share.id,
        "document_id": share.document_id,
        "owner_id": share.owner_id,
        "recipient_id": share.recipient_id,
        "recipient_name": recipient.name if recipient else "Unknown",
        "recipient_email": recipient.email if recipient else "",
        "permission": share.permission,
        "is_active": share.is_active,
        "created_at": share.created_at,
        "revoked_at": share.revoked_at,
    }


def authorize_document_access(
    db: Session,
    *,
    document_id: uuid.UUID,
    current_user: User,
    required_permission: str,
) -> tuple[Document, str, bool]:
    """
    Evaluate fresh authorization directly against PostgreSQL on every request.
    Never caches decisions. Returns (document, effective_permission, is_owner).
    """
    doc = _get_active_document_or_404(db, document_id)

    if doc.owner_id == current_user.id:
        return doc, "download", True

    share = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.document_id == doc.id,
            DocumentShare.recipient_id == current_user.id,
            DocumentShare.is_active.is_(True),
            DocumentShare.revoked_at.is_(None),
        )
        .first()
    )
    if share is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )

    if required_permission == "download" and share.permission != "download":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Download permission denied; your access level is view-only.",
        )

    return doc, share.permission, False


def delete_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: User,
    storage: StorageService | None = None,
) -> None:
    """Soft-delete document atomically, revoke shares, log DELETE, and delete storage object."""
    doc = _get_active_document_or_404(db, document_id)
    _require_owner_or_admin(doc, actor)

    now = datetime.now(timezone.utc)
    result = db.execute(
        update(Document)
        .where(Document.id == doc.id, Document.is_deleted.is_(False))
        .values(is_deleted=True, deleted_at=now, updated_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    # Invalidate all active shares immediately
    db.execute(
        update(DocumentShare)
        .where(DocumentShare.document_id == doc.id, DocumentShare.is_active.is_(True))
        .values(is_active=False, revoked_at=now)
    )

    record_audit_event(
        db,
        actor_id=actor.id,
        action="DELETE",
        document_id=doc.id,
        target_user_id=doc.owner_id if actor.id != doc.owner_id else None,
        metadata={
            "filename": doc.original_filename,
            "by_admin": actor.id != doc.owner_id and actor.role == "admin",
        },
    )
    db.commit()

    store = storage or StorageService()
    try:
        store.delete_object(doc.storage_path)
    except StorageError:
        # Document is already marked deleted in DB so it cannot be accessed anymore
        pass
