import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_current_user, require_csrf
from app.email import EmailDeliveryError, EmailSender
from app.models import (
    AuditLog,
    Organization,
    OrganizationActivity,
    OrganizationInvitation,
    OrganizationJoinRequest,
    OrganizationMember,
    Role,
    Team,
    TeamInvitation,
    TeamMember,
    User,
    UserActivity,
    UserProfile,
    utcnow,
)
from app.schemas import (
    InvitationTokenRequest,
    MembershipUpdate,
    OrganizationCreate,
    OrganizationInviteCreate,
    OrganizationJoinDecision,
    OrganizationResponse,
    OrganizationUpdate,
    TeamCreate,
    TeamInviteCreate,
    TeamMembershipUpdate,
    TeamUpdate,
)
from app.security import digest_token, generate_token

logger = logging.getLogger(__name__)
router = APIRouter(tags=["organizations and teams"])
INVITATION_TTL = timedelta(days=7)
ORG_MANAGERS = {"owner", "admin"}
TEAM_MANAGERS = {"owner", "admin", "event_manager"}


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_expired(expires_at: datetime) -> bool:
    return _as_utc(expires_at) <= utcnow()


def _role(db: Session, scope: str, name: str) -> Role:
    role = db.scalar(select(Role).where(Role.scope == scope, Role.name == name))
    if role is None:
        raise HTTPException(status_code=503, detail=f"{scope.title()} roles are not initialized.")
    return role


def _membership(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    active_only: bool = True,
) -> tuple[OrganizationMember, Role] | None:
    query = (
        select(OrganizationMember, Role)
        .join(Role, Role.id == OrganizationMember.role_id)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
            Organization.status == "active",
            Role.scope == "organization",
        )
    )
    if active_only:
        query = query.where(OrganizationMember.status == "active")
    return db.execute(query).first()


def _require_org(
    db: Session,
    organization_id: uuid.UUID,
    user: User,
    allowed: set[str] | None = None,
    *,
    lock: bool = False,
) -> tuple[Organization, OrganizationMember | None, Role | None]:
    organization_query = select(Organization).where(Organization.id == organization_id)
    if lock:
        organization_query = organization_query.with_for_update()
    organization = db.scalar(organization_query)
    if organization is None or organization.status != "active":
        raise HTTPException(status_code=404, detail="Organization not found.")
    membership = _membership(db, organization_id, user.id)
    if membership is None:
        if organization.visibility == "public" and allowed is None:
            return organization, None, None
        raise HTTPException(status_code=404, detail="Organization not found.")
    member, role = membership
    if allowed and role.name not in allowed:
        raise HTTPException(status_code=403, detail="Insufficient organization permissions.")
    return organization, member, role


def _log_org(db: Session, organization_id: uuid.UUID, user_id: uuid.UUID, event: str, description: str) -> None:
    db.add(OrganizationActivity(
        organization_id=organization_id,
        actor_user_id=user_id,
        event_type=event,
        description=description,
    ))
    db.add(AuditLog(actor_user_id=user_id, event_type=event, target_id=str(organization_id)))


def _org_response(org: Organization, role: Role | None) -> OrganizationResponse:
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        role=role.name if role else "public",
        description=org.description,
        logo_url=org.logo_url,
        website=org.website,
        organization_type=org.organization_type,
        country=org.country,
        contact_email=org.contact_email,
        visibility=org.visibility,
        status=org.status,
    )


def _team_role(db: Session, team_id: uuid.UUID, user_id: uuid.UUID) -> tuple[TeamMember, Role] | None:
    return db.execute(
        select(TeamMember, Role)
        .join(Role, Role.id == TeamMember.role_id)
        .where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
            TeamMember.status == "active",
            Role.scope == "team",
        )
    ).first()


def _revoke_team_invitations(
    db: Session,
    team_id: uuid.UUID,
    email: str,
    revoked_at: datetime,
) -> None:
    db.execute(
        update(TeamInvitation)
        .where(
            TeamInvitation.team_id == team_id,
            TeamInvitation.email == email,
            TeamInvitation.status == "pending",
        )
        .values(status="revoked", revoked_at=revoked_at)
    )


def _transition_invitation(
    db: Session,
    invitation: OrganizationInvitation | TeamInvitation,
    status_value: str,
    timestamp_field: str | None = None,
) -> None:
    values: dict[str, object] = {"status": status_value}
    if timestamp_field is not None:
        values[timestamp_field] = utcnow()
    result = db.execute(
        update(type(invitation))
        .where(
            type(invitation).id == invitation.id,
            type(invitation).status == "pending",
        )
        .values(**values)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invitation is invalid or already used.")
    db.expire(invitation)


def _revoke_member_invitations(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    revoked_at: datetime,
) -> None:
    email = db.scalar(select(User.email).where(User.id == user_id))
    if email is None:
        return
    db.execute(
        update(OrganizationInvitation)
        .where(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.email == email,
            OrganizationInvitation.status == "pending",
        )
        .values(status="revoked", revoked_at=revoked_at)
    )
    team_ids = select(Team.id).where(Team.organization_id == organization_id)
    db.execute(
        update(TeamInvitation)
        .where(
            TeamInvitation.team_id.in_(team_ids),
            TeamInvitation.email == email,
            TeamInvitation.status == "pending",
        )
        .values(status="revoked", revoked_at=revoked_at)
    )


def _remove_org_team_memberships(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    captain = db.scalar(
        select(TeamMember.id)
        .join(Team, Team.id == TeamMember.team_id)
        .join(Role, Role.id == TeamMember.role_id)
        .where(
            Team.organization_id == organization_id,
            Team.status == "active",
            TeamMember.user_id == user_id,
            TeamMember.status == "active",
            Role.scope == "team",
            Role.name == "captain",
        )
        .limit(1)
    )
    if captain is not None:
        raise HTTPException(
            status_code=409,
            detail="Transfer team captaincy before leaving or suspending this organization member.",
        )
    now = utcnow()
    _revoke_member_invitations(db, organization_id, user_id, now)
    memberships = db.scalars(
        select(TeamMember)
        .join(Team, Team.id == TeamMember.team_id)
        .where(
            Team.organization_id == organization_id,
            TeamMember.user_id == user_id,
            TeamMember.status == "active",
        )
    ).all()
    for membership in memberships:
        membership.status = "removed"
        membership.removed_at = now


def _require_team(
    db: Session,
    team_id: uuid.UUID,
    user: User,
    *,
    manager: bool = False,
    lock: bool = False,
) -> tuple[Team, Organization, TeamMember | None, Role | None]:
    team_query = select(Team).where(Team.id == team_id)
    if lock:
        team_query = team_query.with_for_update()
    team = db.scalar(team_query)
    if team is None or team.status != "active":
        raise HTTPException(status_code=404, detail="Team not found.")
    organization, org_member, org_role = _require_org(
        db, team.organization_id, user
    )
    member_role = _team_role(db, team.id, user.id)
    if org_member is None and team.visibility != "public":
        raise HTTPException(status_code=404, detail="Team not found.")
    if manager:
        is_org_manager = org_role is not None and org_role.name in TEAM_MANAGERS
        is_team_captain = member_role is not None and member_role[1].name == "captain"
        if not (is_org_manager or is_team_captain):
            raise HTTPException(status_code=403, detail="Insufficient team permissions.")
    elif (
        team.visibility == "private"
        and member_role is None
        and not (org_role and org_role.name in TEAM_MANAGERS)
    ):
        raise HTTPException(status_code=404, detail="Team not found.")
    return team, organization, member_role[0] if member_role else None, member_role[1] if member_role else None


def _team_payload(db: Session, team: Team) -> dict:
    captain = db.execute(
        select(User.username, UserProfile.full_name)
        .join(TeamMember, TeamMember.user_id == User.id)
        .join(Role, Role.id == TeamMember.role_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(
            TeamMember.team_id == team.id,
            TeamMember.status == "active",
            Role.scope == "team",
            Role.name == "captain",
        )
    ).first()
    return {
        "id": team.id,
        "organization_id": team.organization_id,
        "name": team.name,
        "slug": team.slug,
        "description": team.description,
        "logo_url": team.logo_url,
        "visibility": team.visibility,
        "max_members": team.max_members,
        "status": team.status,
        "captain": {"username": captain.username, "full_name": captain.full_name} if captain else None,
        "created_at": team.created_at,
        "updated_at": team.updated_at,
    }


def _invite_email(
    sender: EmailSender,
    recipient: str,
    community_name: str,
    token: str,
    *,
    invitation_type: str,
) -> None:
    frontend = get_settings().frontend_origin.rstrip("/")
    invitation_url = f"{frontend}/invitations#type={invitation_type}&token={token}"
    sender.send(
        recipient,
        f"Invitation to {community_name} on TechGaule",
        f"You have been invited to join {community_name}.\n\n"
        f"Sign in to TechGaule to accept or reject the invitation:\n{invitation_url}\n",
    )


@router.post("/organizations", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    if user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Verify your email before creating an organization.")
    owner_role = _role(db, "organization", "owner")
    organization = Organization(
        name=payload.name.strip(),
        slug=payload.slug,
        description=payload.description,
        logo_url=str(payload.logo_url) if payload.logo_url else None,
        website=str(payload.website) if payload.website else None,
        organization_type=payload.organization_type,
        country=payload.country,
        contact_email=str(payload.contact_email).lower() if payload.contact_email else None,
        visibility=payload.visibility,
        status="active",
        created_by_id=user.id,
    )
    db.add(organization)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Organization slug is already in use.")
    db.add(OrganizationMember(
        organization_id=organization.id,
        user_id=user.id,
        role_id=owner_role.id,
        status="active",
        joined_at=utcnow(),
    ))
    _log_org(db, organization.id, user.id, "organization.created", "Organization created")
    db.commit()
    db.refresh(organization)
    return _org_response(organization, owner_role)


@router.get("/organizations", response_model=list[OrganizationResponse])
def list_organizations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    records = db.execute(
        select(Organization, Role)
        .outerjoin(
            OrganizationMember,
            and_(
                OrganizationMember.organization_id == Organization.id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == "active",
            ),
        )
        .outerjoin(
            Role,
            and_(Role.id == OrganizationMember.role_id, Role.scope == "organization"),
        )
        .where(
            Organization.status == "active",
            or_(Organization.visibility == "public", OrganizationMember.id.is_not(None)),
        )
        .order_by(Organization.name)
    ).all()
    return [_org_response(org, role) for org, role in records]


@router.get("/organizations/{organization_id}", response_model=OrganizationResponse)
def get_organization(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    org = db.get(Organization, organization_id)
    if org is None or org.status != "active":
        raise HTTPException(status_code=404, detail="Organization not found.")
    membership = _membership(db, org.id, user.id)
    if membership is None and org.visibility != "public":
        raise HTTPException(status_code=404, detail="Organization not found.")
    return _org_response(org, membership[1] if membership else None)


@router.patch("/organizations/{organization_id}", response_model=OrganizationResponse)
def update_organization(
    organization_id: uuid.UUID,
    payload: OrganizationUpdate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    org, _, role = _require_org(db, organization_id, user, ORG_MANAGERS)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None and field in {"logo_url", "website", "contact_email"}:
            value = str(value).lower() if field == "contact_email" else str(value)
        setattr(org, field, value)
    _log_org(db, org.id, user.id, "organization.updated", "Organization settings updated")
    db.commit()
    return _org_response(org, role)


@router.delete("/organizations/{organization_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_organization(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    org, _, _ = _require_org(db, organization_id, user, {"owner"})
    org.status = "archived"
    _log_org(db, org.id, user.id, "organization.archived", "Organization archived")
    db.commit()


@router.get("/organizations/{organization_id}/members")
def list_members(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _, member, _ = _require_org(db, organization_id, user)
    if member is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    rows = db.execute(
        select(OrganizationMember, User, UserProfile, Role)
        .join(User, User.id == OrganizationMember.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(OrganizationMember.organization_id == organization_id)
        .order_by(OrganizationMember.created_at)
    ).all()
    return {"items": [{
        "id": member.id,
        "username": member_user.username,
        "full_name": profile.full_name if profile else "",
        "role": role.name,
        "status": member.status,
        "joined_at": member.joined_at,
    } for member, member_user, profile, role in rows]}


@router.patch("/organizations/{organization_id}/members/{member_id}")
def update_member(
    organization_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: MembershipUpdate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, _, actor_role = _require_org(db, organization_id, user, ORG_MANAGERS)
    member = db.scalar(
        select(OrganizationMember)
        .where(OrganizationMember.id == member_id, OrganizationMember.organization_id == org.id)
        .with_for_update()
    )
    if member is None or member.status == "removed":
        raise HTTPException(status_code=404, detail="Member not found.")
    current_role = db.get(Role, member.role_id)
    if current_role is None or current_role.scope != "organization":
        raise HTTPException(status_code=409, detail="Membership role is invalid.")
    if current_role.name == "owner":
        raise HTTPException(status_code=409, detail="Transfer ownership before changing the current owner.")
    if member.user_id == user.id:
        raise HTTPException(status_code=409, detail="Use the leave-organization action to remove yourself.")

    changes = payload.model_dump(exclude_unset=True)
    if "role" in changes:
        requested = changes["role"]
        if requested == "admin" and actor_role.name != "owner":
            raise HTTPException(status_code=403, detail="Only the owner can assign organization admins.")
        member.role_id = _role(db, "organization", requested).id
    if "status" in changes:
        if changes["status"] in {"removed", "suspended"}:
            _remove_org_team_memberships(db, org.id, member.user_id)
        member.status = changes["status"]
        member.removed_at = utcnow() if member.status == "removed" else None
    _log_org(db, org.id, user.id, "organization.member_updated", "Organization membership updated")
    db.commit()
    return {"id": member.id, "status": member.status, "role": db.get(Role, member.role_id).name}


@router.delete("/organizations/{organization_id}/members/{member_id}")
def remove_member(
    organization_id: uuid.UUID,
    member_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, _, _ = _require_org(db, organization_id, user, ORG_MANAGERS)
    member = db.scalar(
        select(OrganizationMember)
        .where(OrganizationMember.id == member_id, OrganizationMember.organization_id == org.id)
        .with_for_update()
    )
    if member is None or member.status == "removed":
        raise HTTPException(status_code=404, detail="Member not found.")
    role = db.get(Role, member.role_id)
    if role and role.name == "owner":
        raise HTTPException(status_code=409, detail="Transfer ownership before removing the owner.")
    _remove_org_team_memberships(db, org.id, member.user_id)
    member.status = "removed"
    member.removed_at = utcnow()
    _log_org(db, org.id, user.id, "organization.member_removed", "Organization member removed")
    db.commit()
    return {"status": "removed"}


@router.post("/organizations/{organization_id}/leave")
def leave_organization(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    membership = _membership(db, organization_id, user.id)
    if membership is None:
        raise HTTPException(status_code=404, detail="Organization membership not found.")
    member, role = membership
    if role.name == "owner":
        raise HTTPException(status_code=409, detail="Transfer ownership before leaving the organization.")
    _remove_org_team_memberships(db, organization_id, user.id)
    member.status = "removed"
    member.removed_at = utcnow()
    _log_org(db, organization_id, user.id, "organization.member_left", "Member left organization")
    db.commit()
    return {"status": "removed"}


@router.post("/organizations/{organization_id}/transfer-ownership")
def transfer_ownership(
    organization_id: uuid.UUID,
    new_owner_member_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, current_owner, _ = _require_org(db, organization_id, user, {"owner"}, lock=True)
    target = db.scalar(
        select(OrganizationMember)
        .where(
            OrganizationMember.id == new_owner_member_id,
            OrganizationMember.organization_id == org.id,
            OrganizationMember.status == "active",
        )
        .with_for_update()
    )
    if target is None or target.user_id == user.id:
        raise HTTPException(status_code=404, detail="Active organization member not found.")
    owner = _role(db, "organization", "owner")
    admin = _role(db, "organization", "admin")
    current_owner.role_id = admin.id
    target.role_id = owner.id
    org.created_by_id = target.user_id
    _log_org(db, org.id, user.id, "organization.ownership_transferred", "Organization ownership transferred")
    db.commit()
    return {"organization_id": org.id, "owner_member_id": target.id}


@router.post("/organizations/{organization_id}/invitations", status_code=status.HTTP_201_CREATED)
def create_organization_invitation(
    organization_id: uuid.UUID,
    payload: OrganizationInviteCreate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, _, actor_role = _require_org(db, organization_id, user, ORG_MANAGERS)
    identity = payload.email_or_username.strip().lower()
    invited_user = db.scalar(
        select(User).where((User.email == identity) | (User.username == identity), User.status == "active")
    )
    email = invited_user.email if invited_user else identity
    if "@" not in email:
        raise HTTPException(status_code=404, detail="User or email address not found.")
    if payload.role == "admin" and actor_role.name != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can invite organization admins.")
    membership = _membership(db, org.id, invited_user.id, active_only=False) if invited_user else None
    if membership and membership[0].status != "removed":
        raise HTTPException(status_code=409, detail="User already has an organization membership.")
    role = _role(db, "organization", payload.role)
    raw_token = generate_token()
    invitation = OrganizationInvitation(
        organization_id=org.id,
        email=email,
        role_id=role.id,
        invited_by_id=user.id,
        token_hash=digest_token(raw_token),
        expires_at=utcnow() + INVITATION_TTL,
        status="pending",
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A pending invitation already exists for this email.")
    settings = get_settings()
    if settings.brevo_api_key and settings.mail_from:
        try:
            _invite_email(
                EmailSender(settings),
                email,
                org.name,
                raw_token,
                invitation_type="organization",
            )
        except EmailDeliveryError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="Invitation email could not be delivered.") from exc
    elif settings.environment == "development":
        logger.info("Organization invitation created for organization_id=%s", org.id)
    else:
        db.rollback()
        raise HTTPException(status_code=503, detail="Invitation email delivery is not configured.")
    _log_org(db, org.id, user.id, "organization.member_invited", "Organization invitation created")
    db.commit()
    result = {"id": invitation.id, "status": invitation.status, "expires_at": invitation.expires_at}
    if not settings.brevo_api_key and settings.environment == "development":
        result["development_token"] = raw_token
    return result


@router.get("/organizations/{organization_id}/invitations")
def list_organization_invitations(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_org(db, organization_id, user, ORG_MANAGERS)
    now = utcnow()
    db.execute(
        update(OrganizationInvitation)
        .where(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.status == "pending",
            OrganizationInvitation.expires_at <= now,
        )
        .values(status="expired")
    )
    rows = db.scalars(
        select(OrganizationInvitation)
        .where(OrganizationInvitation.organization_id == organization_id)
        .order_by(OrganizationInvitation.created_at.desc())
    ).all()
    db.commit()
    return {"items": [{
        "id": row.id,
        "email": row.email,
        "status": row.status,
        "expires_at": row.expires_at,
        "created_at": row.created_at,
    } for row in rows]}


@router.delete("/organizations/{organization_id}/invitations/{invitation_id}")
def revoke_organization_invitation(
    organization_id: uuid.UUID,
    invitation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, _, _ = _require_org(db, organization_id, user, ORG_MANAGERS)
    invite = db.scalar(select(OrganizationInvitation).where(
        OrganizationInvitation.id == invitation_id,
        OrganizationInvitation.organization_id == org.id,
    ).with_for_update())
    if invite is None or invite.status != "pending":
        raise HTTPException(status_code=404, detail="Pending invitation not found.")
    _transition_invitation(db, invite, "revoked", "revoked_at")
    _log_org(db, org.id, user.id, "organization.invitation_revoked", "Organization invitation revoked")
    db.commit()
    return {"status": "revoked"}


def _consume_invitation(
    db: Session,
    raw_token: str,
    user: User,
    invitation_model: type[OrganizationInvitation] | type[TeamInvitation],
) -> tuple[OrganizationInvitation | TeamInvitation, bool]:
    invitation = db.scalar(
        select(invitation_model)
        .where(invitation_model.token_hash == digest_token(raw_token))
        .with_for_update()
    )
    if invitation is None or invitation.status != "pending":
        raise HTTPException(status_code=400, detail="Invitation is invalid or already used.")
    if _is_expired(invitation.expires_at):
        _transition_invitation(db, invitation, "expired")
        db.commit()
        raise HTTPException(status_code=400, detail="Invitation has expired.")
    if invitation.email.lower() != user.email.lower() or user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Verify and sign in with the invited email address.")
    return invitation, True


@router.post("/invitations/accept")
def accept_organization_invitation(
    payload: InvitationTokenRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    invitation, _ = _consume_invitation(db, payload.token, user, OrganizationInvitation)
    org_invite = invitation
    organization = db.get(Organization, org_invite.organization_id)
    if organization is None or organization.status != "active":
        raise HTTPException(status_code=404, detail="Organization not found.")
    existing = db.scalar(select(OrganizationMember).where(
        OrganizationMember.organization_id == org_invite.organization_id,
        OrganizationMember.user_id == user.id,
    ).with_for_update())
    if existing is not None and existing.status != "removed":
        raise HTTPException(status_code=409, detail="You are already a member of this organization.")
    if (
        existing is not None
        and existing.removed_at is not None
        and _as_utc(org_invite.created_at) <= _as_utc(existing.removed_at)
    ):
        _transition_invitation(db, org_invite, "revoked", "revoked_at")
        db.commit()
        raise HTTPException(status_code=400, detail="Invitation predates the member's removal.")
    _transition_invitation(db, org_invite, "accepted", "accepted_at")
    if existing is None:
        db.add(OrganizationMember(
            organization_id=org_invite.organization_id,
            user_id=user.id,
            role_id=org_invite.role_id,
            status="active",
            joined_at=utcnow(),
        ))
    else:
        existing.role_id = org_invite.role_id
        existing.status = "active"
        existing.joined_at = utcnow()
        existing.removed_at = None
    _log_org(db, org_invite.organization_id, user.id, "organization.member_joined", "Invitation accepted")
    db.add(UserActivity(user_id=user.id, event_type="organization.joined", description="Joined an organization"))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Membership changed while accepting the invitation.")
    return {"status": "active", "organization_id": org_invite.organization_id}


@router.post("/invitations/reject")
def reject_organization_invitation(
    payload: InvitationTokenRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    invitation, _ = _consume_invitation(db, payload.token, user, OrganizationInvitation)
    _transition_invitation(db, invitation, "rejected", "rejected_at")
    _log_org(
        db,
        invitation.organization_id,
        user.id,
        "organization.invitation_rejected",
        "Organization invitation rejected",
    )
    db.commit()
    return {"status": invitation.status}


@router.post("/organizations/{organization_id}/join-requests", status_code=status.HTTP_201_CREATED)
def request_organization_membership(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, organization_id)
    if org is None or org.status != "active" or org.visibility != "public":
        raise HTTPException(status_code=404, detail="Public organization not found.")
    if user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Verify your email before requesting membership.")
    membership = _membership(db, org.id, user.id, active_only=False)
    if membership and membership[0].status == "active":
        raise HTTPException(status_code=409, detail="You are already an organization member.")
    request_row = OrganizationJoinRequest(organization_id=org.id, user_id=user.id, status="pending")
    db.add(request_row)
    _log_org(db, org.id, user.id, "organization.join_requested", "Membership requested")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A pending membership request already exists.")
    return {"id": request_row.id, "status": request_row.status}


@router.get("/organizations/{organization_id}/join-requests")
def list_join_requests(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_org(db, organization_id, user, ORG_MANAGERS)
    rows = db.execute(
        select(OrganizationJoinRequest, User.username, UserProfile.full_name)
        .join(User, User.id == OrganizationJoinRequest.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(OrganizationJoinRequest.organization_id == organization_id,
               OrganizationJoinRequest.status == "pending")
        .order_by(OrganizationJoinRequest.created_at)
    ).all()
    return {"items": [{
        "id": row.id,
        "username": username,
        "full_name": full_name or "",
        "created_at": row.created_at,
    } for row, username, full_name in rows]}


@router.patch("/organizations/{organization_id}/join-requests/{request_id}")
def review_join_request(
    organization_id: uuid.UUID,
    request_id: uuid.UUID,
    payload: OrganizationJoinDecision,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, _, _ = _require_org(db, organization_id, user, ORG_MANAGERS)
    request_row = db.scalar(select(OrganizationJoinRequest).where(
        OrganizationJoinRequest.id == request_id,
        OrganizationJoinRequest.organization_id == org.id,
        OrganizationJoinRequest.status == "pending",
    ).with_for_update())
    if request_row is None:
        raise HTTPException(status_code=404, detail="Pending membership request not found.")
    request_row.status = payload.status
    request_row.reviewed_by_id = user.id
    request_row.reviewed_at = utcnow()
    if payload.status == "approved":
        member_role = _role(db, "organization", "member")
        existing = db.scalar(select(OrganizationMember).where(
            OrganizationMember.organization_id == org.id,
            OrganizationMember.user_id == request_row.user_id,
        ).with_for_update())
        if existing and existing.status != "removed":
            raise HTTPException(status_code=409, detail="User already has an active membership.")
        if existing:
            existing.status = "active"
            existing.role_id = member_role.id
            existing.joined_at = utcnow()
            existing.removed_at = None
        else:
            db.add(OrganizationMember(
                organization_id=org.id,
                user_id=request_row.user_id,
                role_id=member_role.id,
                status="active",
                joined_at=utcnow(),
            ))
    _log_org(db, org.id, user.id, f"organization.join_request_{payload.status}", "Membership request reviewed")
    db.commit()
    return {"id": request_row.id, "status": request_row.status}


@router.get("/organizations/{organization_id}/dashboard")
def organization_dashboard(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    org, member, role = _require_org(db, organization_id, user)
    if member is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    active_members = db.scalar(select(func.count(OrganizationMember.id)).where(
        OrganizationMember.organization_id == org.id,
        OrganizationMember.status == "active",
    )) or 0
    teams = db.scalar(select(func.count(Team.id)).where(Team.organization_id == org.id, Team.status == "active")) or 0
    pending_invites = pending_requests = 0
    if role and role.name in ORG_MANAGERS:
        pending_invites = db.scalar(select(func.count(OrganizationInvitation.id)).where(
            OrganizationInvitation.organization_id == org.id,
            OrganizationInvitation.status == "pending",
            OrganizationInvitation.expires_at > utcnow(),
        )) or 0
        pending_requests = db.scalar(select(func.count(OrganizationJoinRequest.id)).where(
            OrganizationJoinRequest.organization_id == org.id,
            OrganizationJoinRequest.status == "pending",
        )) or 0
    activity = db.scalars(select(OrganizationActivity).where(
        OrganizationActivity.organization_id == org.id
    ).order_by(OrganizationActivity.created_at.desc()).limit(10)).all()
    return {
        "organization": _org_response(org, role),
        "active_members": active_members,
        "teams": teams,
        "pending_invitations": pending_invites if role and role.name in ORG_MANAGERS else None,
        "pending_join_requests": pending_requests if role and role.name in ORG_MANAGERS else None,
        "recent_activity": [{
            "event_type": row.event_type,
            "description": row.description,
            "created_at": row.created_at,
        } for row in activity],
    }


@router.get("/organizations/{organization_id}/teams")
def list_teams(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    org, member, role = _require_org(db, organization_id, user)
    query = select(Team).where(Team.organization_id == org.id, Team.status == "active")
    if member is None:
        query = query.where(Team.visibility == "public")
    elif role.name not in TEAM_MANAGERS:
        query = query.where(
            (Team.visibility == "public")
            | Team.id.in_(select(TeamMember.team_id).where(
                TeamMember.user_id == user.id,
                TeamMember.status == "active",
            ))
        )
    teams = db.scalars(query.order_by(Team.name)).all()
    return {"items": [_team_payload(db, team) for team in teams]}


@router.post("/organizations/{organization_id}/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    organization_id: uuid.UUID,
    payload: TeamCreate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org, _, _ = _require_org(db, organization_id, user, TEAM_MANAGERS)
    team = Team(
        organization_id=org.id,
        name=payload.name.strip(),
        slug=payload.slug,
        description=payload.description,
        logo_url=str(payload.logo_url) if payload.logo_url else None,
        visibility=payload.visibility,
        max_members=payload.max_members,
        created_by_id=user.id,
        status="active",
    )
    db.add(team)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Team slug is already in use in this organization.")
    captain = _role(db, "team", "captain")
    db.add(TeamMember(team_id=team.id, user_id=user.id, role_id=captain.id, status="active", joined_at=utcnow()))
    _log_org(db, org.id, user.id, "team.created", f"Team {team.name} created")
    db.commit()
    db.refresh(team)
    return _team_payload(db, team)


@router.get("/teams/{team_id}")
def get_team(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    team, _, _, _ = _require_team(db, team_id, user)
    return _team_payload(db, team)


@router.patch("/teams/{team_id}")
def update_team(
    team_id: uuid.UUID,
    payload: TeamUpdate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, _, _ = _require_team(db, team_id, user, manager=True)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "logo_url" and value is not None:
            value = str(value)
        setattr(team, field, value)
    _log_org(db, org.id, user.id, "team.updated", f"Team {team.name} updated")
    db.commit()
    return _team_payload(db, team)


@router.delete("/teams/{team_id}")
def archive_team(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, _, _ = _require_team(db, team_id, user, manager=True)
    team.status = "archived"
    _log_org(db, org.id, user.id, "team.archived", f"Team {team.name} archived")
    db.commit()
    return {"status": "archived"}


@router.get("/teams/{team_id}/members")
def list_team_members(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_team(db, team_id, user)
    rows = db.execute(
        select(TeamMember, User, UserProfile, Role)
        .join(User, User.id == TeamMember.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .join(Role, Role.id == TeamMember.role_id)
        .where(TeamMember.team_id == team_id, TeamMember.status == "active")
        .order_by(TeamMember.created_at)
    ).all()
    return {"items": [{
        "id": membership.id,
        "username": member_user.username,
        "full_name": profile.full_name if profile else "",
        "role": role.name,
        "joined_at": membership.joined_at,
    } for membership, member_user, profile, role in rows]}


@router.post("/teams/{team_id}/join")
def join_team(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, _, _ = _require_team(db, team_id, user, lock=True)
    if team.visibility != "public":
        raise HTTPException(status_code=404, detail="Team not found.")
    if _membership(db, org.id, user.id) is None:
        raise HTTPException(status_code=403, detail="Join the organization before joining a team.")
    count = db.scalar(select(func.count(TeamMember.id)).where(
        TeamMember.team_id == team.id,
        TeamMember.status == "active",
    )) or 0
    if count >= team.max_members:
        raise HTTPException(status_code=409, detail="Team has reached its member limit.")
    existing = db.scalar(select(TeamMember).where(
        TeamMember.team_id == team.id,
        TeamMember.user_id == user.id,
    ))
    member_role = _role(db, "team", "member")
    if existing and existing.status != "removed":
        raise HTTPException(status_code=409, detail="You are already a team member.")
    if existing:
        existing.status = "active"
        existing.role_id = member_role.id
        existing.joined_at = utcnow()
        existing.removed_at = None
    else:
        db.add(TeamMember(team_id=team.id, user_id=user.id, role_id=member_role.id, status="active", joined_at=utcnow()))
    _log_org(db, org.id, user.id, "team.member_joined", f"Member joined team {team.name}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Team membership changed while joining.")
    return {"status": "active"}


@router.post("/teams/{team_id}/leave")
def leave_team(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, member, role = _require_team(db, team_id, user, lock=True)
    if member is None:
        raise HTTPException(status_code=404, detail="Team membership not found.")
    if role and role.name == "captain":
        raise HTTPException(status_code=409, detail="Transfer captaincy before leaving.")
    _revoke_team_invitations(db, team.id, user.email, utcnow())
    member.status = "removed"
    member.removed_at = utcnow()
    _log_org(db, org.id, user.id, "team.member_left", f"Member left team {team.name}")
    db.commit()
    return {"status": "removed"}


@router.post("/teams/{team_id}/invitations", status_code=status.HTTP_201_CREATED)
def create_team_invitation(
    team_id: uuid.UUID,
    payload: TeamInviteCreate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, _, _ = _require_team(db, team_id, user, manager=True)
    identity = payload.email_or_username.strip().lower()
    invitee = db.scalar(select(User).where(
        (User.email == identity) | (User.username == identity),
        User.status == "active",
    ))
    email = invitee.email if invitee else identity
    if "@" not in email:
        raise HTTPException(status_code=404, detail="User or email address not found.")
    if invitee and _team_role(db, team.id, invitee.id):
        raise HTTPException(status_code=409, detail="User is already a team member.")
    token = generate_token()
    invitation = TeamInvitation(
        team_id=team.id,
        email=email,
        invited_by_id=user.id,
        token_hash=digest_token(token),
        expires_at=utcnow() + INVITATION_TTL,
        status="pending",
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A pending team invitation already exists.")
    settings = get_settings()
    if settings.brevo_api_key and settings.mail_from:
        try:
            _invite_email(
                EmailSender(settings),
                email,
                team.name,
                token,
                invitation_type="team",
            )
        except EmailDeliveryError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="Invitation email could not be delivered.") from exc
    elif settings.environment != "development":
        db.rollback()
        raise HTTPException(status_code=503, detail="Invitation email delivery is not configured.")
    _log_org(db, org.id, user.id, "team.member_invited", f"Team invitation created for {team.name}")
    db.commit()
    response = {"id": invitation.id, "status": invitation.status, "expires_at": invitation.expires_at}
    if not settings.brevo_api_key and settings.environment == "development":
        response["development_token"] = token
    return response


@router.get("/teams/{team_id}/invitations")
def list_team_invitations(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    team, _, _, _ = _require_team(db, team_id, user, manager=True)
    now = utcnow()
    db.execute(
        update(TeamInvitation)
        .where(
            TeamInvitation.team_id == team.id,
            TeamInvitation.status == "pending",
            TeamInvitation.expires_at <= now,
        )
        .values(status="expired")
    )
    invitations = db.scalars(
        select(TeamInvitation)
        .where(TeamInvitation.team_id == team.id)
        .order_by(TeamInvitation.created_at.desc())
    ).all()
    db.commit()
    return {
        "items": [
            {
                "id": invitation.id,
                "email": invitation.email,
                "status": invitation.status,
                "expires_at": invitation.expires_at,
                "created_at": invitation.created_at,
            }
            for invitation in invitations
        ]
    }


@router.delete("/teams/{team_id}/invitations/{invitation_id}")
def revoke_team_invitation(
    team_id: uuid.UUID,
    invitation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, _, _ = _require_team(db, team_id, user, manager=True)
    invitation = db.scalar(
        select(TeamInvitation)
        .where(
            TeamInvitation.id == invitation_id,
            TeamInvitation.team_id == team.id,
        )
        .with_for_update()
    )
    if invitation is None or invitation.status != "pending":
        raise HTTPException(status_code=404, detail="Pending team invitation not found.")
    _transition_invitation(db, invitation, "revoked", "revoked_at")
    _log_org(db, org.id, user.id, "team.invitation_revoked", "Team invitation revoked")
    db.commit()
    return {"status": "revoked"}


@router.post("/team-invitations/accept")
def accept_team_invitation(
    payload: InvitationTokenRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    invitation, _ = _consume_invitation(db, payload.token, user, TeamInvitation)
    team_invite = invitation
    team = db.scalar(
        select(Team).where(Team.id == team_invite.team_id).with_for_update()
    )
    if team is None or team.status != "active" or _membership(db, team.organization_id, user.id) is None:
        raise HTTPException(status_code=403, detail="Active organization membership is required.")
    count = db.scalar(select(func.count(TeamMember.id)).where(
        TeamMember.team_id == team.id,
        TeamMember.status == "active",
    )) or 0
    if count >= team.max_members:
        raise HTTPException(status_code=409, detail="Team has reached its member limit.")
    existing = db.scalar(select(TeamMember).where(
        TeamMember.team_id == team.id,
        TeamMember.user_id == user.id,
    ).with_for_update())
    if existing and existing.status != "removed":
        raise HTTPException(status_code=409, detail="You are already a team member.")
    if (
        existing is not None
        and existing.removed_at is not None
        and _as_utc(team_invite.created_at) <= _as_utc(existing.removed_at)
    ):
        _transition_invitation(db, team_invite, "revoked", "revoked_at")
        db.commit()
        raise HTTPException(status_code=400, detail="Invitation predates the member's removal.")
    _transition_invitation(db, team_invite, "accepted", "accepted_at")
    member_role = _role(db, "team", "member")
    if existing:
        existing.status = "active"
        existing.role_id = member_role.id
        existing.joined_at = utcnow()
        existing.removed_at = None
    else:
        db.add(TeamMember(team_id=team.id, user_id=user.id, role_id=member_role.id, status="active", joined_at=utcnow()))
    _log_org(db, team.organization_id, user.id, "team.member_joined", "Team invitation accepted")
    db.commit()
    return {"status": "active", "team_id": team.id}


@router.post("/team-invitations/reject")
def reject_team_invitation(
    payload: InvitationTokenRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    invitation, _ = _consume_invitation(db, payload.token, user, TeamInvitation)
    team_invite = invitation
    _transition_invitation(db, team_invite, "rejected", "rejected_at")
    team = db.get(Team, team_invite.team_id)
    if team is not None:
        _log_org(db, team.organization_id, user.id, "team.invitation_rejected", "Team invitation rejected")
    db.commit()
    return {"status": team_invite.status}


@router.get("/teams/{team_id}/dashboard")
def team_dashboard(
    team_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    team, org, _, _ = _require_team(db, team_id, user)
    members = db.scalar(select(func.count(TeamMember.id)).where(
        TeamMember.team_id == team.id,
        TeamMember.status == "active",
    )) or 0
    captain = db.execute(
        select(User.username, UserProfile.full_name)
        .join(TeamMember, TeamMember.user_id == User.id)
        .join(Role, Role.id == TeamMember.role_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(TeamMember.team_id == team.id, TeamMember.status == "active", Role.name == "captain")
    ).first()
    return {
        "team": _team_payload(db, team),
        "organization": {"id": org.id, "name": org.name, "slug": org.slug},
        "active_members": members,
        "captain": {"username": captain.username, "full_name": captain.full_name} if captain else None,
    }


@router.patch("/teams/{team_id}/members/{member_id}")
def update_team_member(
    team_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: TeamMembershipUpdate,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    team, org, current_member, current_role = _require_team(
        db, team_id, user, manager=True, lock=True
    )
    member = db.scalar(select(TeamMember).where(
        TeamMember.id == member_id,
        TeamMember.team_id == team.id,
    ).with_for_update())
    if member is None or member.status == "removed":
        raise HTTPException(status_code=404, detail="Team member not found.")
    role = db.get(Role, member.role_id)
    changes = payload.model_dump(exclude_unset=True)
    if role and role.name == "captain" and (
        changes.get("status") in {"removed", "suspended"} or changes.get("role") == "member"
    ):
        raise HTTPException(status_code=409, detail="Transfer captaincy before removing or demoting the captain.")
    if changes.get("role") == "captain" and not (current_role and current_role.name == "captain"):
        raise HTTPException(status_code=403, detail="Only the current captain can transfer captaincy.")
    if "role" in changes:
        member.role_id = _role(db, "team", changes["role"]).id
    if "status" in changes:
        if changes["status"] in {"removed", "suspended"}:
            target_email = db.scalar(select(User.email).where(User.id == member.user_id))
            if target_email is not None:
                _revoke_team_invitations(db, team.id, target_email, utcnow())
        member.status = changes["status"]
        member.removed_at = utcnow() if member.status == "removed" else None
    if changes.get("role") == "captain":
        old = current_member
        if old is None or old.id == member.id:
            raise HTTPException(status_code=409, detail="Select another active team member.")
        old.role_id = _role(db, "team", "member").id
    _log_org(db, org.id, user.id, "team.member_updated", "Team membership updated")
    db.commit()
    return {"id": member.id, "status": member.status, "role": db.get(Role, member.role_id).name}
