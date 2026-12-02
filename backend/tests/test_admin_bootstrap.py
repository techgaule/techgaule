import io
import secrets
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import bootstrap_admin as bootstrap_command
from app.config import Settings
from app.db import Base
from app.models import (
    AuditLog,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
    utcnow,
)
from app.services import admin_bootstrap
from app.services.admin_bootstrap import (
    BOOTSTRAP_COMPLETED_EVENT,
    AdminBootstrapError,
    bootstrap_first_admin,
)

from conftest import csrf, register_and_verify, registration_payload


def test_cli_refuses_noninteractive_secret_input(monkeypatch):
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "argv", ["bootstrap_admin", "--email", "admin@example.com"])
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(
        bootstrap_command,
        "getpass",
        lambda _prompt: pytest.fail("The CLI must not read an echoed secret."),
    )

    with pytest.raises(SystemExit) as raised:
        bootstrap_command.main()

    assert raised.value.code == 2
    assert "interactive terminal" in stderr.getvalue()


def _set_bootstrap_token(monkeypatch, token: str) -> None:
    settings = Settings(
        secret_key=secrets.token_urlsafe(32),
        admin_bootstrap_token=SecretStr(token),
    )
    monkeypatch.setattr(admin_bootstrap, "get_settings", lambda: settings)


def test_operator_bootstrap_grants_first_admin_and_is_not_a_public_route(
    api, monkeypatch
):
    client, sender, Session = api
    user_data = register_and_verify(client, sender)
    token = secrets.token_urlsafe(32)
    _set_bootstrap_token(monkeypatch, token)

    assert client.post("/api/v1/auth/bootstrap-admin").status_code == 404
    assert client.get("/api/v1/challenge-management/admin/summary").status_code == 403

    with Session() as db:
        email = bootstrap_first_admin(
            db,
            email=user_data["email"],
            supplied_token=token,
        )
        admin_role = db.scalar(
            select(Role).where(
                Role.scope == "platform",
                Role.name == "super_admin",
            )
        )
        assignment = db.scalar(
            select(UserRole).where(
                UserRole.user_id == uuid.UUID(user_data["id"]),
                UserRole.role_id == admin_role.id,
            )
        )
        audit_event = db.scalar(
            select(AuditLog).where(
                AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
            )
        )

    assert email == user_data["email"]
    assert assignment is not None
    assert audit_event.actor_user_id is None
    assert audit_event.target_id == user_data["id"]
    assert token not in repr(audit_event)
    assert client.get("/api/v1/challenge-management/admin/summary").status_code == 200


def test_invalid_bootstrap_token_does_not_change_roles_or_audit(api, monkeypatch):
    client, sender, Session = api
    user_data = register_and_verify(client, sender)
    token = secrets.token_urlsafe(32)
    wrong_token = secrets.token_urlsafe(32)
    _set_bootstrap_token(monkeypatch, token)

    with Session() as db:
        with pytest.raises(AdminBootstrapError, match="Invalid bootstrap credentials") as raised:
            bootstrap_first_admin(
                db,
                email=user_data["email"],
                supplied_token=wrong_token,
            )
        assert token not in str(raised.value)
        assert wrong_token not in str(raised.value)
        assert db.scalar(
            select(AuditLog.id).where(
                AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
            )
        ) is None
        assert db.scalar(
            select(UserRole.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.user_id == uuid.UUID(user_data["id"]),
                Role.scope == "platform",
                Role.name == "super_admin",
            )
        ) is None


@pytest.mark.parametrize("configured_token", ["short", "replace-this-with-a-token-value"])
def test_bootstrap_rejects_weak_configured_secret(api, monkeypatch, configured_token):
    client, sender, Session = api
    user_data = register_and_verify(client, sender)
    _set_bootstrap_token(monkeypatch, configured_token)

    with Session() as db:
        with pytest.raises(AdminBootstrapError, match="independently generated"):
            bootstrap_first_admin(
                db,
                email=user_data["email"],
                supplied_token=configured_token,
            )

        assert db.scalar(
            select(AuditLog.id).where(
                AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
            )
        ) is None


def test_bootstrap_requires_an_active_verified_account(api, monkeypatch):
    client, sender, Session = api
    token = secrets.token_urlsafe(32)
    _set_bootstrap_token(monkeypatch, token)
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf(client),
        json=registration_payload(email="pending@example.com", username="pending"),
    )
    assert response.status_code == 202

    with Session() as db:
        with pytest.raises(AdminBootstrapError, match="email-verified"):
            bootstrap_first_admin(
                db,
                email="pending@example.com",
                supplied_token=token,
            )
        assert db.scalar(
            select(AuditLog.id).where(
                AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
            )
        ) is None


def test_bootstrap_cannot_be_replayed_after_admin_role_is_removed(api, monkeypatch):
    client, sender, Session = api
    user_data = register_and_verify(client, sender)
    token = secrets.token_urlsafe(32)
    _set_bootstrap_token(monkeypatch, token)

    with Session() as db:
        bootstrap_first_admin(
            db,
            email=user_data["email"],
            supplied_token=token,
        )
        assignment = db.scalar(
            select(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.user_id == uuid.UUID(user_data["id"]),
                Role.scope == "platform",
                Role.name == "super_admin",
            )
        )
        db.delete(assignment)
        db.commit()

        with pytest.raises(AdminBootstrapError, match="already used"):
            bootstrap_first_admin(
                db,
                email=user_data["email"],
                supplied_token=token,
            )


def test_bootstrap_refuses_to_change_any_existing_administrator(api, monkeypatch):
    client, sender, Session = api
    existing_admin = register_and_verify(
        client,
        sender,
        email="existing-admin@example.com",
        username="existingadmin",
    )
    candidate = register_and_verify(
        client,
        sender,
        email="candidate@example.com",
        username="candidate",
    )
    token = secrets.token_urlsafe(32)
    _set_bootstrap_token(monkeypatch, token)

    with Session() as db:
        admin_role = db.scalar(
            select(Role).where(
                Role.scope == "platform",
                Role.name == "super_admin",
            )
        )
        existing_assignment = UserRole(
            user_id=uuid.UUID(existing_admin["id"]),
            role_id=admin_role.id,
        )
        db.add(existing_assignment)
        db.commit()
        existing_assignment_id = existing_assignment.id

        with pytest.raises(AdminBootstrapError, match="already exists"):
            bootstrap_first_admin(
                db,
                email=candidate["email"],
                supplied_token=token,
            )

        assert db.get(UserRole, existing_assignment_id) is not None
        assert db.scalar(
            select(UserRole.id).where(
                UserRole.user_id == uuid.UUID(candidate["id"]),
                UserRole.role_id == admin_role.id,
            )
        ) is None
        assert db.scalar(
            select(AuditLog.id).where(
                AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
            )
        ) is None


def test_concurrent_bootstraps_only_grant_one_administrator(tmp_path, monkeypatch):
    token = secrets.token_urlsafe(32)
    _set_bootstrap_token(monkeypatch, token)
    engine = create_engine(
        f"sqlite:///{tmp_path / 'bootstrap-race.db'}",
        connect_args={"timeout": 15},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    user_id = uuid.uuid4()

    with Session() as db:
        role = Role(scope="platform", name="super_admin", description="")
        permission = Permission(key="platform.admin", description="")
        db.add_all([role, permission])
        db.flush()
        db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        db.add(
            User(
                id=user_id,
                username="bootstrap-user",
                email="bootstrap@example.com",
                password_hash="unused",
                email_verified_at=utcnow(),
            )
        )
        db.commit()

    barrier = Barrier(2)

    def attempt_bootstrap():
        with Session() as db:
            barrier.wait(timeout=10)
            try:
                bootstrap_first_admin(
                    db,
                    email="bootstrap@example.com",
                    supplied_token=token,
                )
                return "granted"
            except AdminBootstrapError as exc:
                return str(exc)

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: attempt_bootstrap(), range(2)))

        assert results.count("granted") == 1
        rejected = next(result for result in results if result != "granted")
        assert "already" in rejected
        with Session() as db:
            assert db.scalar(
                select(UserRole.id)
                .join(Role, Role.id == UserRole.role_id)
                .join(RolePermission, RolePermission.role_id == Role.id)
                .join(Permission, Permission.id == RolePermission.permission_id)
                .where(
                    UserRole.user_id == user_id,
                    Permission.key == "platform.admin",
                )
            ) is not None
            assert len(
                db.scalars(
                    select(AuditLog).where(
                        AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
                    )
                ).all()
            ) == 1
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
