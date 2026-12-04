from contextlib import asynccontextmanager
import logging
import math
import re
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from cryptography.fernet import Fernet
from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url

from app.api.routes import academy, auth, challenge_management, ctfd, organizations, users
from app.config import Settings, get_settings
from app.db import engine

logging.basicConfig(level=logging.INFO)

_PLACEHOLDER_MARKERS = (
    "change-me",
    "changeme",
    "default",
    "development",
    "example",
    "password",
    "placeholder",
    "replace",
    "sample",
    "secret",
    "test",
    "your-",
    "your_",
)


def _validate_secret(
    name: str,
    value: str,
    *,
    minimum_length: int = 43,
    minimum_entropy: float = 3.5,
) -> None:
    normalized = value.casefold()
    if not value:
        raise RuntimeError(f"{name} must be configured.")
    if (
        len(value) < minimum_length
        or any(marker in normalized for marker in _PLACEHOLDER_MARKERS)
    ):
        raise RuntimeError(f"{name} must be a high-entropy, non-placeholder secret.")

    frequencies = [value.count(character) / len(value) for character in set(value)]
    entropy = -sum(frequency * math.log2(frequency) for frequency in frequencies)
    if entropy < minimum_entropy:
        raise RuntimeError(f"{name} must be a high-entropy, non-placeholder secret.")


def _is_https_origin(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        parsed.port
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def _is_trusted_internal_ctfd_hostport(value: str) -> bool:
    try:
        parsed = urlsplit(value if "://" in value else f"//{value}")
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme in {"", "http"}
        and parsed.hostname is not None
        and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", parsed.hostname) is not None
        and port == 8000
        and parsed.username is None
        and parsed.password is None
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
    )


def _validate_production_secrets(settings: Settings) -> None:
    try:
        database_url = make_url(settings.database_url)
        database_port = database_url.port
    except (ArgumentError, TypeError, ValueError):
        raise RuntimeError("DATABASE_URL must be a valid PostgreSQL connection URL.") from None
    if (
        database_url.drivername != "postgresql+psycopg"
        or not database_url.host
        or not database_url.username
        or not database_url.password
        or (
            database_port is not None
            and not 1 <= database_port <= 65535
        )
    ):
        raise RuntimeError(
            "DATABASE_URL must use PostgreSQL with an explicit username and password."
        )

    secret_values = [
        ("SECRET_KEY", settings.secret_key),
        ("DATABASE_URL password", database_url.password),
        ("CTFD_INTEGRATION_SECRET", settings.ctfd_integration_secret),
        ("CTFD_ADMIN_TOKEN", settings.ctfd_admin_token),
        ("CHALLENGE_FLAG_ENCRYPTION_KEY", settings.challenge_flag_encryption_key),
    ]
    for name, value in secret_values:
        _validate_secret(name, value)

    try:
        Fernet(settings.challenge_flag_encryption_key.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        raise RuntimeError(
            "CHALLENGE_FLAG_ENCRYPTION_KEY must be a valid Fernet key."
        ) from None

    unique_values: set[str] = set()
    for name, value in secret_values:
        if value in unique_values:
            raise RuntimeError(f"{name} must be independently generated.")
        unique_values.add(value)

    smtp_values = {
        "SMTP_HOST": settings.smtp_host,
        "SMTP_USERNAME": settings.smtp_username,
        "SMTP_PASSWORD": settings.smtp_password,
        "SMTP_FROM_EMAIL": settings.smtp_from_email,
    }
    if any(not value or not value.strip() for value in smtp_values.values()):
        raise RuntimeError(
            "SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL "
            "are required in production."
        )
    _validate_secret(
        "SMTP_PASSWORD",
        settings.smtp_password or "",
        minimum_length=16,
        minimum_entropy=3.0,
    )
    if settings.smtp_password in unique_values:
        raise RuntimeError("SMTP_PASSWORD must be independently generated.")
    if not 1 <= settings.smtp_port <= 65535:
        raise RuntimeError("SMTP_PORT must be between 1 and 65535.")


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
    if settings.environment == "production":
        _validate_production_secrets(settings)
        origins = [settings.frontend_origin, *settings.cors_origins]
        if any(not _is_https_origin(origin) for origin in origins):
            raise RuntimeError("Production frontend and CORS origins must be HTTPS origins.")
        if not _is_https_origin(settings.ctfd_public_url):
            raise RuntimeError("CTFD_PUBLIC_URL must be an HTTPS origin in production.")
        if not _is_trusted_internal_ctfd_hostport(settings.ctfd_internal_url):
            raise RuntimeError("CTFD_INTERNAL_URL must use the trusted internal CTFd service.")
    if settings.ctfd_integration_secret and len(settings.ctfd_integration_secret) < 32:
        raise RuntimeError("CTFD_INTEGRATION_SECRET must contain at least 32 characters.")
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
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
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
    application.include_router(academy.router, prefix="/api/v1")
    application.include_router(challenge_management.router, prefix="/api/v1")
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
