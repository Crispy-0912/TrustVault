"""FastAPI authentication, CSRF, and authorization dependencies."""

from dataclasses import dataclass
from datetime import datetime, timezone
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.session import UserSession
from app.models.user import User
from app.security.tokens import constant_time_compare, hash_token


@dataclass
class AuthContext:
    user: User
    session: UserSession


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """
    Validate the HTTP-only session cookie against PostgreSQL on every request.
    Never trusts client-supplied user IDs or cached permissions.
    """
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    token_hash = hash_token(raw_token)
    session_obj = (
        db.query(UserSession)
        .filter(UserSession.session_token_hash == token_hash)
        .first()
    )
    if session_obj is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session.",
        )

    now = datetime.now(timezone.utc)
    if session_obj.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked.",
        )

    if _ensure_utc(session_obj.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired.",
        )

    user = db.query(User).filter(User.id == session_obj.user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or missing.",
        )

    return AuthContext(user=user, session=session_obj)


def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    return auth.user


def require_csrf(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """
    Enforce CSRF protection for cookie-authenticated state-changing requests.
    Compares X-CSRF-Token header against the session-bound CSRF token in DB
    (and CSRF cookie when present on same-site origins).
    """
    if request.method.upper() in {"GET", "HEAD", "OPTIONS"}:
        return auth

    if not x_csrf_token or not constant_time_compare(x_csrf_token, auth.session.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )

    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if csrf_cookie is not None and not constant_time_compare(csrf_cookie, x_csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF cookie mismatch.",
        )

    return auth


def require_admin(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Restrict access to active administrators."""
    if auth.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return auth


def require_admin_csrf(auth: AuthContext = Depends(require_csrf)) -> AuthContext:
    """Restrict state-changing admin endpoints to admins with valid CSRF tokens."""
    if auth.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return auth
