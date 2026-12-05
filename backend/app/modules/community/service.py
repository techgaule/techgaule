import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Organization, OrganizationMember, Role, Team, TeamMember


def user_organization_roles(db: Session, user_id: uuid.UUID) -> list[str]:
    return db.scalars(
        select(Role.name)
        .join(OrganizationMember, OrganizationMember.role_id == Role.id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == "active",
            Role.scope == "organization",
        )
        .distinct()
        .order_by(Role.name)
    ).all()


def user_organization_count(db: Session, user_id: uuid.UUID) -> int:
    return int(
        db.scalar(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.user_id == user_id,
                OrganizationMember.status == "active",
            )
        )
        or 0
    )


def user_community_summary(db: Session, user_id: uuid.UUID) -> dict:
    organization_rows = db.execute(
        select(Organization, OrganizationMember, Role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == "active",
            Organization.status == "active",
            Role.scope == "organization",
        )
        .order_by(Organization.name)
    ).all()

    team_rows = db.execute(
        select(Team, Organization, TeamMember, Role)
        .join(Organization, Organization.id == Team.organization_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .join(Role, Role.id == TeamMember.role_id)
        .where(
            TeamMember.user_id == user_id,
            TeamMember.status == "active",
            Team.status == "active",
            Organization.status == "active",
            Role.scope == "team",
        )
        .order_by(Organization.name, Team.name)
    ).all()

    return {
        "organizations": [
            {
                "id": str(organization.id),
                "name": organization.name,
                "slug": organization.slug,
                "role": role.name,
                "visibility": organization.visibility,
                "organization_type": organization.organization_type,
                "description": organization.description,
                "status": organization.status,
            }
            for organization, membership, role in organization_rows
        ],
        "teams": [
            {
                "id": str(team.id),
                "organization_id": str(organization.id),
                "organization_name": organization.name,
                "name": team.name,
                "slug": team.slug,
                "role": role.name,
                "visibility": team.visibility,
                "status": team.status,
            }
            for team, organization, membership, role in team_rows
        ],
    }
