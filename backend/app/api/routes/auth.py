"""Authentication and user lookup routes."""

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, get_current_user, require_csrf
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserLookupResponse, UserResponse
from app.services.auth_service import login_user, logout_session, register_user

router = APIRouter(tags=["Authentication"])


def _set_auth_cookies(
    response: Response,
    *,
    raw_session_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.SESSION_TTL_MINUTES * 60
    samesite = settings.COOKIE_SAMESITE
    secure = settings.COOKIE_SECURE or (samesite == "none")

    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_session_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    samesite = settings.COOKIE_SAMESITE
    secure = settings.COOKIE_SECURE or (samesite == "none")
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/", samesite=samesite, secure=secure)
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/", samesite=samesite, secure=secure)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    user, session_obj, raw_token = register_user(
        db,
        name=payload.name,
        email=payload.email,
        password=payload.password,
        settings=settings,
    )
    _set_auth_cookies(
        response,
        raw_session_token=raw_token,
        csrf_token=session_obj.csrf_token,
        settings=settings,
    )
    return AuthResponse(
        user=UserResponse.model_validate(user),
        csrf_token=session_obj.csrf_token,
        expires_at=session_obj.expires_at,
    )


@router.post("/auth/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    user, session_obj, raw_token = login_user(
        db,
        email=payload.email,
        password=payload.password,
        client_ip=_client_ip(request),
        settings=settings,
    )
    _set_auth_cookies(
        response,
        raw_session_token=raw_token,
        csrf_token=session_obj.csrf_token,
        settings=settings,
    )
    return AuthResponse(
        user=UserResponse.model_validate(user),
        csrf_token=session_obj.csrf_token,
        expires_at=session_obj.expires_at,
    )


@router.post("/auth/logout")
def logout(
    response: Response,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    logout_session(db, session_obj=auth.session)
    _clear_auth_cookies(response, settings)
    return {"message": "Logged out successfully."}


@router.get("/auth/me", response_model=AuthResponse)
def get_me(auth: AuthContext = Depends(get_auth_context)):
    return AuthResponse(
        user=UserResponse.model_validate(auth.user),
        csrf_token=auth.session.csrf_token,
        expires_at=auth.session.expires_at,
    )


@router.get("/users/search", response_model=list[UserLookupResponse])
def search_users(
    email: str = Query(min_length=3, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search active registered users by email substring for document sharing."""
    term = email.strip().lower()
    users = (
        db.query(User)
        .filter(
            User.is_active.is_(True),
            User.id != current_user.id,
            User.email.contains(term),
        )
        .order_by(User.email.asc())
        .limit(10)
        .all()
    )
    return [UserLookupResponse(id=u.id, name=u.name, email=u.email) for u in users]
