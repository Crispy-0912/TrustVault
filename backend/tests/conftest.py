"""Pytest fixtures for TrustVault security test suite."""

import os
import sys
from pathlib import Path
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.database.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.auth_service import ensure_bootstrap_admin, login_rate_limiter  # noqa: E402


@pytest.fixture()
def test_env(tmp_path):
    """Create an isolated database (via Alembic migrations) and private storage dir per test."""
    db_path = tmp_path / "test_trustvault.db"
    storage_dir = tmp_path / "private_storage"
    db_url = f"sqlite:///{db_path.as_posix()}"

    os.environ["DATABASE_URL"] = db_url
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["LOCAL_STORAGE_DIR"] = str(storage_dir)
    os.environ["ENVIRONMENT"] = "test"
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["MAX_UPLOAD_BYTES"] = str(1024 * 1024)  # 1 MB in tests for fast oversized check
    os.environ["BOOTSTRAP_ADMIN_NAME"] = "Security Admin"
    os.environ["BOOTSTRAP_ADMIN_EMAIL"] = "admin@example.com"
    os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "AdminPass123!"

    get_settings.cache_clear()
    settings = get_settings()

    # Run real Alembic migrations so triggers, indexes, and constraints match production design
    alembic_cfg = Config(str(ROOT_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(ROOT_DIR / "migrations"))
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    # Bootstrap admin cleanly
    db = TestingSessionLocal()
    try:
        ensure_bootstrap_admin(db, settings)
    finally:
        db.close()

    app = create_app()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    login_rate_limiter.clear_all()

    yield {
        "app": app,
        "SessionLocal": TestingSessionLocal,
        "engine": engine,
        "settings": settings,
        "storage_dir": storage_dir,
    }

    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


class UserClient:
    """Helper wrapping TestClient with automatic CSRF header injection for an authenticated user."""

    def __init__(self, app, email: str, name: str, password: str, register_first: bool = True):
        self.client = TestClient(app)
        self.email = email
        self.name = name
        self.password = password
        self.csrf_token = ""
        self.user_id = None

        if register_first:
            resp = self.client.post(
                "/api/auth/register",
                json={"name": name, "email": email, "password": password},
            )
            assert resp.status_code == 201, resp.text
        else:
            resp = self.client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            assert resp.status_code == 200, resp.text

        data = resp.json()
        self.csrf_token = data["csrf_token"]
        self.user_id = data["user"]["id"]

    def headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf_token} if self.csrf_token else {}

    def post(self, url: str, **kwargs):
        headers = {**self.headers(), **kwargs.pop("headers", {})}
        return self.client.post(url, headers=headers, **kwargs)

    def patch(self, url: str, **kwargs):
        headers = {**self.headers(), **kwargs.pop("headers", {})}
        return self.client.patch(url, headers=headers, **kwargs)

    def delete(self, url: str, **kwargs):
        headers = {**self.headers(), **kwargs.pop("headers", {})}
        return self.client.delete(url, headers=headers, **kwargs)

    def get(self, url: str, **kwargs):
        return self.client.get(url, **kwargs)


@pytest.fixture()
def actors(test_env):
    """Provision Alice (owner), Bob (recipient), Charlie (unauthorized), and Admin."""
    app = test_env["app"]
    alice = UserClient(app, "alice@example.com", "Alice Owner", "AlicePass123!")
    bob = UserClient(app, "bob@example.com", "Bob Recipient", "BobPass123!")
    charlie = UserClient(app, "charlie@example.com", "Charlie Stranger", "CharliePass123!")
    admin = UserClient(
        app,
        "admin@example.com",
        "Security Admin",
        "AdminPass123!",
        register_first=False,
    )
    return {
        "alice": alice,
        "bob": bob,
        "charlie": charlie,
        "admin": admin,
        "anon": TestClient(app),
        **test_env,
    }
