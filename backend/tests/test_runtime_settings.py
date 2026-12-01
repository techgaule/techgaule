import pytest
from pydantic import ValidationError

from app.config import Settings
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


def test_environment_must_be_a_known_canonical_value():
    with pytest.raises(ValidationError):
        build_settings(environment="prod")


@pytest.mark.parametrize("environment", ["test", "staging", "production"])
def test_non_development_requires_secure_cookies(environment):
    with pytest.raises(RuntimeError, match="Secure cookies"):
        validate_runtime_settings(build_settings(environment=environment))


def test_production_requires_https_origins():
    settings = build_settings(environment="production", cookie_secure=True)

    with pytest.raises(RuntimeError, match="HTTPS origins"):
        validate_runtime_settings(settings)


def test_production_accepts_secure_cookies_and_https_origins():
    settings = build_settings(
        environment="production",
        cookie_secure=True,
        frontend_origin="https://techgaule.example",
        allowed_origins="https://techgaule.example,https://www.techgaule.example",
        ctfd_public_url="https://ctf.techgaule.example",
    )

    validate_runtime_settings(settings)


def test_development_can_use_http_and_insecure_cookies():
    validate_runtime_settings(build_settings())
