from contextlib import asynccontextmanager
import logging
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, ctfd, organizations, users
from app.config import Settings, get_settings
from app.db import engine

logging.basicConfig(level=logging.INFO)


def validate_runtime_settings(settings: Settings) -> None:
    if len(settings.secret_key.encode("utf-8")) < 32:
        raise RuntimeError("SECRET_KEY must contain at least 32 characters.")
    if settings.environment != "development" and not settings.cookie_secure:
        raise RuntimeError("Secure cookies must be enabled outside development.")
    if not settings.cors_origins:
        raise RuntimeError("At least one explicit CORS origin must be configured.")
    if "*" in settings.cors_origins:
        raise RuntimeError("Wildcard CORS origins are not allowed.")
    if settings.frontend_origin.rstrip("/") not in settings.cors_origins:
        raise RuntimeError("FRONTEND_ORIGIN must be included in ALLOWED_ORIGINS.")
    if settings.environment == "production" and any(
        urlsplit(origin).scheme != "https"
        for origin in [settings.frontend_origin, *settings.cors_origins]
    ):
        raise RuntimeError("HTTPS origins must be configured in production.")
    if settings.ctfd_integration_secret and len(settings.ctfd_integration_secret) < 32:
        raise RuntimeError("CTFD_INTEGRATION_SECRET must contain at least 32 characters.")
    if (
        settings.environment == "production"
        and settings.ctfd_integration_secret
        and urlsplit(settings.ctfd_public_url).scheme != "https"
    ):
        raise RuntimeError("CTFD_PUBLIC_URL must use HTTPS in production.")
    if not 1 <= settings.session_ttl_days <= 30:
        raise RuntimeError("SESSION_TTL_DAYS must be between 1 and 30.")


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        validate_runtime_settings(app_settings)
        yield

    application = FastAPI(
        title=app_settings.app_name,
        version="0.2.0",
        description="TechGaule API with a separate CTFd service and database.",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
        expose_headers=["Retry-After"],
    )

    @application.middleware("http")
    async def validate_origin(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") not in app_settings.cors_origins:
                return JSONResponse(status_code=403, content={"detail": "Origin is not allowed."})
        response = await call_next(request)
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @application.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(auth.router, prefix="/api/v1")
    application.include_router(ctfd.router, prefix="/api/v1")
    application.include_router(organizations.router, prefix="/api/v1")
    application.include_router(users.router, prefix="/api/v1")

    @application.get("/ready", tags=["health"])
    def ready() -> dict[str, str]:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
        return {"status": "ready"}

    return application


app = create_app()
