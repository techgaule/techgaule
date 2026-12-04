from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "TechGaule API"
    environment: Literal["development", "test", "staging", "production"] = "development"
    database_url: str = "sqlite:///./techgaule.db"
    secret_key: str = ""
    google_client_id: str | None = None
    frontend_origin: str = "http://localhost:3000"
    allowed_origins: str = "http://localhost:3000"
    cookie_secure: bool = False
    session_ttl_days: int = 7
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_use_tls: bool = True
    redis_url: str = "redis://redis:6379/0"
    avatar_storage_dir: str = "/var/lib/techgaule/avatars"
    avatar_max_bytes: int = 2 * 1024 * 1024
    ctfd_public_url: str = "http://localhost:8001"
    ctfd_internal_url: str = "http://ctfd:8000"
    ctfd_integration_secret: str = ""
    ctfd_admin_token: str = ""
    ctfd_handoff_ttl_seconds: int = 60
    challenge_flag_encryption_key: str = ""
    challenge_draft_storage_dir: str = "/var/lib/techgaule/challenge-drafts"
    admin_bootstrap_token: SecretStr | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver_for_render_postgres(cls, value: object) -> object:
        if isinstance(value, str):
            for prefix in ("postgres://", "postgresql://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
