"""Document upload, listing, preview, download, sharing, revocation, and deletion routes."""

import uuid
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_current_user, require_csrf
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.document import (
    DocumentDetailOut,
    DocumentOut,
    ShareCreateRequest,
    ShareOut,
    ShareUpdateRequest,
    SharedDocumentOut,
)
from app.security.file_validation import build_content_disposition
from app.services.audit_service import record_audit_event
from app.services.document_service import (
    authorize_document_access,
    delete_document,
    get_document_detail,
    list_document_shares,
    list_owned_documents,
    list_shared_with_user,
    revoke_share,
    share_document,
    update_share_permission,
    upload_document,
)
from app.services.storage_service import StorageError, StorageService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document_route(
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Upload a private document after validating size and real content magic bytes."""
    max_bytes = settings.MAX_UPLOAD_BYTES
    # Read at most max_bytes + 1 so oversized uploads fail fast without exhausting memory
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
        )

    doc = upload_document(
        db,
        owner=auth.user,
        raw_filename=file.filename,
        content=content,
        settings=settings,
    )
    return DocumentOut(
        id=doc.id,
        owner_id=doc.owner_id,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        file_size=doc.file_size,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        recipient_count=0,
        is_shared=False,
    )


@router.get("/mine", response_model=list[DocumentOut])
def get_my_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_owned_documents(db, current_user.id)


@router.get("/shared-with-me", response_model=list[SharedDocumentOut])
def get_shared_with_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_shared_with_user(db, current_user.id)


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document_metadata(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_document_detail(db, document_id=document_id, current_user=current_user)


@router.get("/{document_id}/preview")
def preview_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Stream document inline for authenticated owner or active VIEW/DOWNLOAD recipient."""
    doc, permission, is_owner = authorize_document_access(
        db,
        document_id=document_id,
        current_user=current_user,
        required_permission="view",
    )

    store = StorageService(settings)
    try:
        stream = store.stream_bytes(doc.storage_path)
        first_chunk = next(stream, b"")
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored document content unavailable.",
        ) from exc

    record_audit_event(
        db,
        actor_id=current_user.id,
        action="VIEW",
        document_id=doc.id,
        target_user_id=doc.owner_id if not is_owner else None,
        metadata={"permission_used": permission, "is_owner": is_owner},
    )
    db.commit()

    def _body_iter():
        if first_chunk:
            yield first_chunk
        yield from stream

    headers = {
        "Content-Disposition": build_content_disposition("inline", doc.original_filename),
        "Cache-Control": "no-store, no-cache, must-revalidate, private",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(_body_iter(), media_type=doc.mime_type, headers=headers)


@router.get("/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Stream document as attachment only for owner or active DOWNLOAD recipient."""
    doc, permission, is_owner = authorize_document_access(
        db,
        document_id=document_id,
        current_user=current_user,
        required_permission="download",
    )

    store = StorageService(settings)
    try:
        stream = store.stream_bytes(doc.storage_path)
        first_chunk = next(stream, b"")
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored document content unavailable.",
        ) from exc

    record_audit_event(
        db,
        actor_id=current_user.id,
        action="DOWNLOAD",
        document_id=doc.id,
        target_user_id=doc.owner_id if not is_owner else None,
        metadata={"permission_used": permission, "is_owner": is_owner},
    )
    db.commit()

    def _body_iter():
        if first_chunk:
            yield first_chunk
        yield from stream

    headers = {
        "Content-Disposition": build_content_disposition("attachment", doc.original_filename),
        "Cache-Control": "no-store, no-cache, must-revalidate, private",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(_body_iter(), media_type=doc.mime_type, headers=headers)


@router.delete("/{document_id}")
def delete_document_route(
    document_id: uuid.UUID,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    delete_document(
        db,
        document_id=document_id,
        actor=auth.user,
        storage=StorageService(settings),
    )
    return {"message": "Document deleted."}


@router.get("/{document_id}/shares", response_model=list[ShareOut])
def list_shares_route(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_document_shares(db, document_id=document_id, current_user=current_user)


@router.post("/{document_id}/shares", response_model=ShareOut, status_code=status.HTTP_201_CREATED)
def create_share_route(
    document_id: uuid.UUID,
    payload: ShareCreateRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    return share_document(
        db,
        document_id=document_id,
        actor=auth.user,
        recipient_email=payload.recipient_email,
        permission=payload.permission,
    )


@router.patch("/{document_id}/shares/{share_id}", response_model=ShareOut)
def update_share_route(
    document_id: uuid.UUID,
    share_id: uuid.UUID,
    payload: ShareUpdateRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    return update_share_permission(
        db,
        document_id=document_id,
        share_id=share_id,
        actor=auth.user,
        permission=payload.permission,
    )


@router.post("/{document_id}/shares/{share_id}/revoke", response_model=ShareOut)
def revoke_share_route(
    document_id: uuid.UUID,
    share_id: uuid.UUID,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    return revoke_share(
        db,
        document_id=document_id,
        share_id=share_id,
        actor=auth.user,
    )
