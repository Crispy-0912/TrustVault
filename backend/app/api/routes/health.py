"""Health-check endpoint verifying database and private storage connectivity."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.services.storage_service import StorageService

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Verify PostgreSQL/DB and private storage connectivity."""
    db_ok = False
    db_status = "error"
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        db_status = "connected"
    except Exception as exc:  # noqa: BLE001
        db_status = f"error:{exc.__class__.__name__}"

    storage_ok, storage_status = StorageService(settings).check_health()

    overall_ok = db_ok and storage_ok
    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ok" if overall_ok else "degraded",
        "database": db_status,
        "storage": storage_status,
        "environment": settings.ENVIRONMENT,
    }
