"""Authentication, session management, and admin bootstrap services."""

from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.session import UserSession
from app.models.user import User
from app.security.passwords import hash_password, verify_password
from app.security.rate_limit import LoginRateLimiter
from app.security.tokens import generate_csrf_token, generate_session_token, hash_token
from app.services.audit_service import record_audit_event

# Module-level rate limiter (can be reset in tests)
login_rate_limiter = LoginRateLimiter()


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _create_session_for_user(db: Session, user: User, settings: Settings) -> tuple[UserSession, str]:
    raw_token = generate_session_token()
    csrf_token = generate_csrf_token()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.SESSION_TTL_MINUTES)

    session_obj = UserSession(
        user_id=user.id,
        session_token_hash=hash_token(raw_token),
        csrf_token=csrf_token,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(session_obj)
    db.flush()
    return session_obj, raw_token


def register_user(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    settings: Settings | None = None,
) -> tuple[User, UserSession, str]:
    """Register a standard non-admin user, start a session, and log REGISTER."""
    cfg = settings or get_settings()
    normalized = normalize_email(email)

    existing = db.query(User).filter(User.email == normalized).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        name=name.strip(),
        email=normalized,
        password_hash=hash_password(password),
        role="user",  # Never allow role selection during public registration
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    session_obj, raw_token = _create_session_for_user(db, user, cfg)
    record_audit_event(
        db,
        actor_id=user.id,
        action="REGISTER",
        target_user_id=user.id,
        metadata={"role": user.role},
    )
    db.commit()
    db.refresh(user)
    db.refresh(session_obj)
    return user, session_obj, raw_token


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    client_ip: str,
    settings: Settings | None = None,
) -> tuple[User, UserSession, str]:
    """Authenticate credentials with rate limiting, create session, and log LOGIN."""
    cfg = settings or get_settings()
    normalized = normalize_email(email)

    # Configure limiter from current settings
    login_rate_limiter.max_attempts = cfg.LOGIN_RATE_LIMIT_MAX_ATTEMPTS
    login_rate_limiter.window_seconds = cfg.LOGIN_RATE_LIMIT_WINDOW_SECONDS

    account_key = f"login:{client_ip}:{normalized}"
    blocked, retry_after = login_rate_limiter.is_blocked(account_key)
    if blocked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.query(User).filter(User.email == normalized).first()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        login_rate_limiter.record_failure(account_key)
        record_audit_event(
            db,
            actor_id=user.id if user is not None else None,
            action="LOGIN_FAILED",
            target_user_id=user.id if user is not None else None,
            metadata={"reason": "invalid_credentials_or_inactive"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    login_rate_limiter.reset(account_key)
    session_obj, raw_token = _create_session_for_user(db, user, cfg)
    record_audit_event(
        db,
        actor_id=user.id,
        action="LOGIN",
        target_user_id=user.id,
        metadata={"role": user.role},
    )
    db.commit()
    db.refresh(user)
    db.refresh(session_obj)
    return user, session_obj, raw_token


def logout_session(db: Session, *, session_obj: UserSession) -> None:
    """Invalidate a server-side session atomically and log LOGOUT once."""
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(UserSession)
        .where(UserSession.id == session_obj.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    if result.rowcount == 1:
        record_audit_event(
            db,
            actor_id=session_obj.user_id,
            action="LOGOUT",
            target_user_id=session_obj.user_id,
            metadata={"session_id": str(session_obj.id)},
        )
    db.commit()


def ensure_bootstrap_admin(db: Session, settings: Settings | None = None) -> User | None:
    """Create the initial admin account from environment variables if configured and absent."""
    cfg = settings or get_settings()
    email = normalize_email(cfg.BOOTSTRAP_ADMIN_EMAIL) if cfg.BOOTSTRAP_ADMIN_EMAIL else ""
    password = cfg.BOOTSTRAP_ADMIN_PASSWORD
    name = (cfg.BOOTSTRAP_ADMIN_NAME or "TrustVault Administrator").strip()

    if not email or not password:
        return None

    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        return existing

    admin = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.flush()
    record_audit_event(
        db,
        actor_id=admin.id,
        action="ADMIN_ACTION",
        target_user_id=admin.id,
        metadata={"operation": "bootstrap_admin_created"},
    )
    db.commit()
    db.refresh(admin)
    return admin
