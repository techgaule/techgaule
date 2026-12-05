from collections.abc import Callable
from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import (
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
    UserSession,
)
from app.security import constant_time_equal, digest_token

SESSION_COOKIE = "tg_session"
CSRF_COOKIE = "tg_csrf"


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> UserSession:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == digest_token(token),
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None or _utc(session.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return session


def get_current_user(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, session.user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return user


def has_platform_permission(
    db: Session,
    user_id: UUID,
    permission_key: str,
) -> bool:
    permission_id = db.scalar(
        select(Permission.id)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.user_id == user_id,
            Role.scope == "platform",
            Permission.key == permission_key,
        )
    )
    return permission_id is not None


def require_csrf(
    request: Request,
    db: Session = Depends(get_db),
) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE, "")
    header_token = request.headers.get("x-csrf-token", "")
    if not cookie_token or not header_token or not constant_time_equal(cookie_token, header_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token.")

    session_token = request.cookies.get(SESSION_COOKIE)
    if session_token:
        session = db.scalar(
            select(UserSession).where(
                UserSession.token_hash == digest_token(session_token),
                UserSession.revoked_at.is_(None),
            )
        )
        if session is not None and not constant_time_equal(
            session.csrf_token_hash, digest_token(cookie_token)
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token.")


def require_platform_permission(permission_key: str) -> Callable:
    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not has_platform_permission(db, user.id, permission_key):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions.")
        return user

    return dependency


def cookie_options() -> dict:
    return {
        "httponly": True,
        "secure": get_settings().cookie_secure,
        "samesite": "lax",
        "path": "/",
    }
