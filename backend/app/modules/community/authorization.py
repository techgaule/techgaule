from collections.abc import Callable
import uuid

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import OrganizationMember, Role, User


def require_organization_role(
    organization_id: uuid.UUID,
    allowed_roles: set[str] | None = None,
) -> Callable:
    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> OrganizationMember:
        membership = db.scalar(
            select(OrganizationMember)
            .join(Role, Role.id == OrganizationMember.role_id)
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user.id,
                Role.scope == "organization",
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
            )
        if allowed_roles:
            role = db.get(Role, membership.role_id)
            if role is None or role.name not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions.",
                )
        return membership

    return dependency