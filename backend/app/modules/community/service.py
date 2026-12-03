import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OrganizationMember, Role


def user_organization_roles(db: Session, user_id: uuid.UUID) -> list[str]:
    return db.scalars(
        select(Role.name)
        .join(OrganizationMember, OrganizationMember.role_id == Role.id)
        .where(
            OrganizationMember.user_id == user_id,
            Role.scope == "organization",
        )
    ).all()