import os
import uuid
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("SECRET_KEY", "local-test-secret-not-for-production-000000000000")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("FRONTEND_ORIGIN", "http://localhost:3000")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("AVATAR_STORAGE_DIR", "/tmp/techgaule-test-avatars")
os.environ.setdefault(
    "CHALLENGE_FLAG_ENCRYPTION_KEY",
    "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
)
os.environ.setdefault(
    "CHALLENGE_DRAFT_STORAGE_DIR",
    "/tmp/techgaule-test-challenge-drafts",
)
os.environ.setdefault(
    "LAB_ANSWER_HMAC_KEY",
    "local-test-lab-answer-hmac-key-not-for-production-0000000000",
)
os.environ.setdefault("CTFD_PUBLIC_URL", "http://localhost:8001")
os.environ.setdefault("CTFD_INTEGRATION_SECRET", "test-ctfd-integration-secret-with-at-least-32-characters")

from app.config import get_settings
from app.db import Base, get_db
from app.email import EmailDeliveryError
from app.main import create_app
from app.models import Permission, Role, RolePermission
from app.security import generate_token
from app.api.routes.auth import get_email_sender

get_settings.cache_clear()


class FakeEmailSender:
    def __init__(self):
        self.messages: list[tuple[str, str, str]] = []
        self.fail = False

    def send(self, recipient: str, subject: str, text: str) -> None:
        if self.fail:
            raise EmailDeliveryError("Test email delivery failure.")
        self.messages.append((recipient, subject, text))

    def token_for(self, subject: str) -> str:
        message = next(message for message in reversed(self.messages) if message[1] == subject)
        query = parse_qs(urlparse(next(line for line in message[2].splitlines() if "#token=" in line)).fragment)
        return query["token"][0]


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("CHALLENGE_DRAFT_STORAGE_DIR", str(tmp_path / "challenge-drafts"))
    get_settings.cache_clear()
    test_database_url = os.environ.get("TEST_DATABASE_URL")
    admin_engine = None
    test_schema = None
    if test_database_url:
        admin_engine = create_engine(test_database_url)
        test_schema = f"tg_test_{uuid.uuid4().hex}"
        with admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{test_schema}"'))
        test_engine = create_engine(
            test_database_url,
            connect_args={"options": f"-csearch_path={test_schema}"},
        )
    else:
        test_engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(test_engine)
    sender = FakeEmailSender()

    with TestingSession() as db:
        role_names = {
            "platform": [
                "super_admin",
                "moderator",
                "event_manager",
                "user",
                "challenge_author",
                "challenge_reviewer",
                "lab_author",
                "lab_publisher",
            ],
            "organization": ["owner", "admin", "event_manager", "challenge_author", "participant", "member"],
            "team": ["captain", "member", "guest"],
        }
        roles = {}
        for scope, names in role_names.items():
            for name in names:
                role = Role(scope=scope, name=name, description="")
                db.add(role)
                roles[(scope, name)] = role
        permissions = {
            key: Permission(key=key, description="")
            for key in (
                "platform.admin",
                "challenges.author",
                "challenges.review",
                "challenges.publish",
                "labs.author",
                "labs.publish",
            )
        }
        db.add_all(permissions.values())
        db.flush()
        grants = [
            ("super_admin", "platform.admin"),
            ("super_admin", "challenges.author"),
            ("super_admin", "challenges.review"),
            ("super_admin", "challenges.publish"),
            ("super_admin", "labs.author"),
            ("super_admin", "labs.publish"),
            ("challenge_author", "challenges.author"),
            ("challenge_reviewer", "challenges.review"),
            ("lab_author", "labs.author"),
            ("lab_publisher", "labs.publish"),
            ("moderator", "challenges.review"),
        ]
        db.add_all(
            RolePermission(
                role_id=roles[("platform", role_name)].id,
                permission_id=permissions[permission_key].id,
            )
            for role_name, permission_key in grants
        )
        db.commit()

    app = create_app()

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_email_sender] = lambda: sender
    with TestClient(app) as client:
        yield client, sender, TestingSession
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    Base.metadata.drop_all(test_engine)
    test_engine.dispose()
    if admin_engine is not None and test_schema is not None:
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{test_schema}" CASCADE'))
        admin_engine.dispose()


def csrf(client: TestClient) -> dict[str, str]:
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    return {"X-CSRF-Token": token}


def registration_payload(email: str = "learner@example.com", username: str = "learner") -> dict:
    return {
        "full_name": "Test Learner",
        "username": username,
        "email": email,
        "password": "StrongPassword!123",
        "confirm_password": "StrongPassword!123",
        "accept_terms": True,
    }


def register_and_verify(client: TestClient, sender: FakeEmailSender, **kwargs) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(**kwargs),
    )
    assert response.status_code == 202, response.text
    assert response.json() == {
        "message": "If registration can proceed, check your email for next steps."
    }
    token = sender.token_for("Verify your TechGaule email")
    verified = client.post(
        "/api/v1/auth/verify-email",
        headers=csrf(client),
        json={"token": token},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["email_verified"] is True
    return verified.json()
