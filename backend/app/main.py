"""FastAPI application entrypoint and security middleware configuration."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, audit, auth, documents, health
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.services.auth_service import ensure_bootstrap_admin


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.BOOTSTRAP_ADMIN_EMAIL and settings.BOOTSTRAP_ADMIN_PASSWORD:
        db = SessionLocal()
        try:
            ensure_bootstrap_admin(db, settings)
        finally:
            db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="TrustVault API",
        version="1.0.0",
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
        expose_headers=["Content-Disposition"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        # Allow inline document preview iframes only from configured frontend origins
        if not request.url.path.endswith("/preview"):
            response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    @app.get("/", tags=["Health"])
    def root_status():
        return {"service": "TrustVault API", "status": "running", "health": "/api/health"}

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    app.include_router(audit.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    return app


app = create_app()
