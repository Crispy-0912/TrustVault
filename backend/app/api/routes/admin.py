"""Administrator governance routes (strictly role-restricted and audited)."""

import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_admin, require_admin_csrf
from app.database.session import get_db
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.session import UserSession
from app.models.share import DocumentShare
from app.models.user import User
from app.schemas.audit import AdminDocumentOut, AdminStatsOut, AdminUserStatusRequest
from app.schemas.auth import UserResponse
from app.services.audit_service import record_audit_event, verify_full_audit_chain

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/stats", response_model=AdminStatsOut)
def get_admin_stats(
    _auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active.is_(True)).count()
    total_documents = db.query(Document).filter(Document.is_deleted.is_(False)).count()
    active_shares = (
        db.query(DocumentShare)
        .filter(DocumentShare.is_active.is_(True), DocumentShare.revoked_at.is_(None))
        .count()
    )
    total_audit_logs = db.query(AuditLog).count()
    chain = verify_full_audit_chain(db)

    return AdminStatsOut(
        total_users=total_users,
        active_users=active_users,
        total_documents=total_documents,
        active_shares=active_shares,
        total_audit_logs=total_audit_logs,
        chain_valid=chain["valid"],
    )


@router.get("/users", response_model=list[UserResponse])
def list_all_users(
    _auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserResponse.model_validate(u) for u in users]


@router.patch("/users/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
):
    if user_id == auth.user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own account.",
        )

    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if target.is_active != payload.is_active:
        target.is_active = payload.is_active
        if not payload.is_active:
            # Immediately revoke all active sessions for deactivated user
            now = datetime.now(timezone.utc)
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
        record_audit_event(
            db,
            actor_id=auth.user.id,
            action="ADMIN_ACTION",
            target_user_id=target.id,
            metadata={"operation": "set_user_active", "is_active": payload.is_active},
        )
        db.commit()
        db.refresh(target)

    return UserResponse.model_validate(target)


@router.get("/documents", response_model=list[AdminDocumentOut])
def list_all_documents_metadata(
    _auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """List document metadata for governance without exposing storage paths or file contents."""
    rows = (
        db.query(Document, User)
        .join(User, Document.owner_id == User.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    share_counts = dict(
        db.query(DocumentShare.document_id, func.count(DocumentShare.id))
        .filter(DocumentShare.is_active.is_(True), DocumentShare.revoked_at.is_(None))
        .group_by(DocumentShare.document_id)
        .all()
    )

    return [
        AdminDocumentOut(
            id=doc.id,
            original_filename=doc.original_filename,
            mime_type=doc.mime_type,
            file_size=doc.file_size,
            owner_id=owner.id,
            owner_email=owner.email,
            owner_name=owner.name,
            active_shares_count=int(share_counts.get(doc.id, 0)),
            is_deleted=doc.is_deleted,
            created_at=doc.created_at,
        )
        for doc, owner in rows
    ]
