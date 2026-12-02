import secrets

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.config import Settings
from app.dependencies import cookie_options
from app.main import validate_runtime_settings


def build_settings(**overrides) -> Settings:
    values = {
        "secret_key": "test-secret-key-with-at-least-32-characters",
        "environment": "development",
        "cookie_secure": False,
        "frontend_origin": "http://localhost:3000",
        "allowed_origins": "http://localhost:3000",
    }
    values.update(overrides)
    return Settings(**values)


def build_production_settings(**overrides) -> Settings:
    values = {
        "secret_key": secrets.token_hex(32),
        "environment": "production",
        "cookie_secure": True,
        "frontend_origin": "https://techgaule.example",
        "allowed_origins": (
            "https://techgaule.example,https://www.techgaule.example"
        ),
        "database_url": (
            "postgresql+psycopg://techgaule:"
            f"{secrets.token_hex(32)}@postgres:5432/techgaule"
        ),
        "smtp_host": "smtp.example.net",
        "smtp_username": "techgaule",
        "smtp_password": secrets.token_urlsafe(24),
        "smtp_from_email": "noreply@techgaule.example",
        "ctfd_public_url": "https://ctf.techgaule.example",
        "ctfd_integration_secret": secrets.token_hex(32),
        "ctfd_admin_token": secrets.token_hex(32),
        "challenge_flag_encryption_key": Fernet.generate_key().decode("ascii"),
    }
    values.update(overrides)
    return Settings(**values)


def test_environment_must_be_a_known_canonical_value():
    with pytest.raises(ValidationError):
        build_settings(environment="prod")


@pytest.mark.parametrize("environment", ["test", "staging", "production"])
def test_non_development_requires_secure_cookies(environment):
    with pytest.raises(RuntimeError, match="Secure cookies"):
        validate_runtime_settings(build_settings(environment=environment))


def test_production_requires_https_origins():
    settings = build_production_settings(
        frontend_origin="http://techgaule.example",
        allowed_origins="http://techgaule.example",
    )

    with pytest.raises(RuntimeError, match="HTTPS origins"):
        validate_runtime_settings(settings)


def test_production_accepts_secure_cookies_and_https_origins():
    validate_runtime_settings(build_production_settings())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("secret_key", "replace-this-with-a-random-64-character-hex-secret"),
        ("ctfd_admin_token", "A" * 64),
        ("ctfd_integration_secret", "replace-this-with-an-integration-secret"),
    ],
)
def test_production_rejects_placeholder_or_weak_secrets_without_echoing_them(
    field, value
):
    settings = build_production_settings(**{field: value})

    with pytest.raises(RuntimeError) as raised:
        validate_runtime_settings(settings)

    assert value not in str(raised.value)


def test_production_rejects_reused_secrets():
    settings = build_production_settings(ctfd_admin_token="independent-placeholder")

    with pytest.raises(RuntimeError, match="high-entropy"):
        validate_runtime_settings(settings)

    settings = build_production_settings()
    settings.ctfd_admin_token = settings.secret_key
    with pytest.raises(RuntimeError, match="independently generated"):
        validate_runtime_settings(settings)


def test_production_requires_smtp_and_valid_flag_encryption_key():
    with pytest.raises(RuntimeError, match="SMTP_HOST"):
        validate_runtime_settings(build_production_settings(smtp_host=None))

    with pytest.raises(RuntimeError, match="Fernet key"):
        validate_runtime_settings(
            build_production_settings(
                challenge_flag_encryption_key=secrets.token_hex(32)
            )
        )


def test_production_requires_postgresql_and_https_ctfd_origin():
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        validate_runtime_settings(
            build_production_settings(database_url="sqlite:///./techgaule.db")
        )

    with pytest.raises(RuntimeError, match="PostgreSQL"):
        validate_runtime_settings(
            build_production_settings(
                database_url=(
                    "postgresql+psycopg://techgaule:"
                    f"{secrets.token_hex(32)}@postgres:70000/techgaule"
                )
            )
        )

    with pytest.raises(RuntimeError, match="CTFD_PUBLIC_URL"):
        validate_runtime_settings(
            build_production_settings(ctfd_public_url="http://ctf.example")
        )


def test_development_can_use_http_and_insecure_cookies():
    validate_runtime_settings(build_settings())


def test_production_auth_cookies_remain_secure_and_host_only(monkeypatch):
    settings = Settings(cookie_secure=True)
    monkeypatch.setattr("app.dependencies.get_settings", lambda: settings)

    options = cookie_options()

    assert options["secure"] is True
    assert options["httponly"] is True
    assert options["samesite"] == "lax"
    assert "domain" not in options
