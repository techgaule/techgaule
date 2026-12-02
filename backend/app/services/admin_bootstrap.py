import secrets

from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog, Permission, Role, RolePermission, User, UserRole

BOOTSTRAP_COMPLETED_EVENT = "platform.admin_bootstrap_completed"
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


class AdminBootstrapError(RuntimeError):
    pass


def _configured_bootstrap_token() -> str:
    settings = get_settings()
    secret = (
        settings.admin_bootstrap_token.get_secret_value()
        if settings.admin_bootstrap_token is not None
        else ""
    )
    if (
        len(secret.encode("utf-8")) < 43
        or any(marker in secret.casefold() for marker in _PLACEHOLDER_MARKERS)
    ):
        raise AdminBootstrapError(
            "ADMIN_BOOTSTRAP_TOKEN must be independently generated and at least 43 bytes."
        )
    if secret in {
        settings.secret_key,
        settings.ctfd_integration_secret,
        settings.ctfd_admin_token,
        settings.challenge_flag_encryption_key,
    }:
        raise AdminBootstrapError("ADMIN_BOOTSTRAP_TOKEN must be independently generated.")
    return secret


def bootstrap_first_admin(db: Session, *, email: str, supplied_token: str) -> str:
    expected_token = _configured_bootstrap_token()
    if not secrets.compare_digest(
        supplied_token.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        raise AdminBootstrapError("Invalid bootstrap credentials.")

    normalized_email = email.strip().lower()
    if not normalized_email:
        raise AdminBootstrapError("A verified user email is required.")

    try:
        with db.begin():
            lock_result = db.execute(
                update(Role)
                .where(Role.scope == "platform", Role.name == "super_admin")
                .values(updated_at=Role.updated_at)
            )
            if lock_result.rowcount != 1:
                raise AdminBootstrapError(
                    "Platform administrator roles are not initialized."
                )

            if db.scalar(
                select(AuditLog.id).where(
                    AuditLog.event_type == BOOTSTRAP_COMPLETED_EVENT
                )
            ):
                raise AdminBootstrapError("First administrator bootstrap was already used.")

            admin_exists = db.scalar(
                select(UserRole.id)
                .join(Role, Role.id == UserRole.role_id)
                .join(RolePermission, RolePermission.role_id == Role.id)
                .join(Permission, Permission.id == RolePermission.permission_id)
                .where(
                    Role.scope == "platform",
                    Permission.key == "platform.admin",
                )
                .limit(1)
            )
            if admin_exists:
                raise AdminBootstrapError(
                    "A platform administrator already exists; bootstrap is disabled."
                )

            admin_role = db.scalar(
                select(Role).where(
                    Role.scope == "platform",
                    Role.name == "super_admin",
                )
            )
            if admin_role is None or db.scalar(
                select(RolePermission.id)
                .join(Permission, Permission.id == RolePermission.permission_id)
                .where(
                    RolePermission.role_id == admin_role.id,
                    Permission.key == "platform.admin",
                )
            ) is None:
                raise AdminBootstrapError(
                    "The platform administrator role is not configured correctly."
                )

            user = db.scalar(
                select(User).where(func.lower(User.email) == normalized_email)
            )
            if (
                user is None
                or user.status != "active"
                or user.email_verified_at is None
            ):
                raise AdminBootstrapError(
                    "No active, email-verified account matches the requested email."
                )

            db.add(UserRole(user_id=user.id, role_id=admin_role.id))
            db.add(
                AuditLog(
                    actor_user_id=None,
                    event_type=BOOTSTRAP_COMPLETED_EVENT,
                    target_id=str(user.id),
                )
            )
            db.flush()
            target_email = user.email
    except OperationalError as exc:
        raise AdminBootstrapError(
            "Could not safely acquire the bootstrap lock; inspect administrator state before retrying."
        ) from exc

    return target_email
