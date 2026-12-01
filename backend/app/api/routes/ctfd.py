from datetime import datetime, timedelta, timezone
import hmac
from urllib.parse import urlsplit
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.dependencies import get_current_user, require_csrf
from app.models import (
    AuditLog,
    CtfdSsoGrant,
    CtfdTeamMapping,
    CtfdUserMapping,
    Organization,
    OrganizationMember,
    Role,
    Team,
    TeamMember,
    User,
    utcnow,
)
from app.schemas import (
    CtfdConsumeRequest,
    CtfdConsumedIdentity,
    CtfdHandoffRequest,
    CtfdHandoffResponse,
    CtfdLinkRequest,
    CtfdStatusRequest,
    CtfdStatusResponse,
    CtfdTeamOption,
    CtfdTeamsResponse,
)
from app.security import digest_token, generate_token

router = APIRouter(prefix="/ctfd", tags=["CTFd integration"])
MAX_HANDOFFS_PER_WINDOW = 10
HANDOFF_WINDOW = timedelta(minutes=10)


def _require_verified_user(user: User) -> None:
    if user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verify your email before opening CTF practice.",
        )


def _require_integration_key(
    x_techgaule_integration_key: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    configured = settings.ctfd_integration_secret
    if (
        len(configured) < 32
        or x_techgaule_integration_key is None
        or not hmac.compare_digest(x_techgaule_integration_key, configured)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Integration authentication failed.",
        )


def _active_team_membership(
    db: Session,
    user_id: uuid.UUID,
    team_id: uuid.UUID,
) -> tuple[Team, Organization, Role] | None:
    row = db.execute(
        select(Team, Organization, Role)
        .join(Organization, Organization.id == Team.organization_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .join(Role, Role.id == TeamMember.role_id)
        .join(
            OrganizationMember,
            (OrganizationMember.organization_id == Organization.id)
            & (OrganizationMember.user_id == user_id),
        )
        .where(
            Team.id == team_id,
            Team.status == "active",
            Organization.status == "active",
            TeamMember.user_id == user_id,
            TeamMember.status == "active",
            OrganizationMember.status == "active",
            Role.scope == "team",
        )
    ).first()
    return (row[0], row[1], row[2]) if row else None


def _active_mapping(
    db: Session,
    user: User,
    team_mapping: CtfdTeamMapping,
) -> tuple[bool, str | None, bool]:
    if team_mapping.solo_user_id is not None:
        return team_mapping.solo_user_id == user.id, user.username, True
    if team_mapping.team_id is None:
        return False, None, False
    row = _active_team_membership(db, user.id, team_mapping.team_id)
    if row is None:
        return False, None, False
    team, organization, role = row
    return True, f"{organization.name} - {team.name}"[:128], role.name == "captain"


def _require_ctfd_configuration(settings: Settings) -> str:
    parsed = urlsplit(settings.ctfd_public_url)
    if (
        len(settings.ctfd_integration_secret) < 32
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or not 1 <= settings.ctfd_handoff_ttl_seconds <= 300
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd integration is not configured.",
        )
    return settings.ctfd_public_url.rstrip("/")


@router.get("/teams", response_model=CtfdTeamsResponse)
def list_ctfd_teams(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CtfdTeamsResponse:
    _require_verified_user(user)
    rows = db.execute(
        select(Team, Organization, Role, CtfdTeamMapping)
        .join(Organization, Organization.id == Team.organization_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .join(Role, Role.id == TeamMember.role_id)
        .join(
            OrganizationMember,
            (OrganizationMember.organization_id == Organization.id)
            & (OrganizationMember.user_id == user.id),
        )
        .outerjoin(CtfdTeamMapping, CtfdTeamMapping.team_id == Team.id)
        .where(
            Team.status == "active",
            Organization.status == "active",
            TeamMember.user_id == user.id,
            TeamMember.status == "active",
            OrganizationMember.status == "active",
            Role.scope == "team",
        )
        .order_by(Organization.name, Team.name)
    ).all()
    options = [
        CtfdTeamOption(
            id=team.id,
            label=f"{organization.name} - {team.name}"[:220],
            role=role.name,
        )
        for team, organization, role, mapping in rows
        if (mapping is not None and mapping.ctfd_team_id is not None)
        or role.name == "captain"
    ]

    user_mapping = db.scalar(
        select(CtfdUserMapping).where(CtfdUserMapping.user_id == user.id)
    )
    selected_team_id = None
    personal_selected = user_mapping is None
    if user_mapping is not None:
        selected_mapping = db.get(CtfdTeamMapping, user_mapping.team_mapping_id)
        if selected_mapping is not None:
            selected_team_id = selected_mapping.team_id
            personal_selected = selected_mapping.solo_user_id == user.id

    return CtfdTeamsResponse(
        teams=options,
        selected_team_id=selected_team_id,
        personal_selected=personal_selected,
    )


@router.post(
    "/handoff",
    response_model=CtfdHandoffResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_ctfd_handoff(
    payload: CtfdHandoffRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CtfdHandoffResponse:
    _require_verified_user(user)
    ctfd_url = _require_ctfd_configuration(settings)

    locked_user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if locked_user is None or locked_user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    if payload.team_id is None:
        team_mapping = db.scalar(
            select(CtfdTeamMapping)
            .where(CtfdTeamMapping.solo_user_id == user.id)
            .with_for_update()
        )
        if team_mapping is None:
            team_mapping = CtfdTeamMapping(solo_user_id=user.id)
            db.add(team_mapping)
            db.flush()
    else:
        membership = _active_team_membership(db, user.id, payload.team_id)
        if membership is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")
        team, _, role = membership
        db.scalar(select(Team).where(Team.id == team.id).with_for_update())
        team_mapping = db.scalar(
            select(CtfdTeamMapping)
            .where(CtfdTeamMapping.team_id == team.id)
            .with_for_update()
        )
        if team_mapping is None:
            if role.name != "captain":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="A team captain must activate this team for CTF practice first.",
                )
            team_mapping = CtfdTeamMapping(team_id=team.id)
            db.add(team_mapping)
            db.flush()
        elif team_mapping.ctfd_team_id is None and role.name != "captain":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A team captain must complete the initial CTFd sign-in first.",
            )

    user_mapping = db.scalar(
        select(CtfdUserMapping)
        .where(CtfdUserMapping.user_id == user.id)
        .with_for_update()
    )
    if user_mapping is None:
        user_mapping = CtfdUserMapping(
            user_id=user.id,
            team_mapping_id=team_mapping.id,
        )
        db.add(user_mapping)
        db.flush()
    elif user_mapping.team_mapping_id != team_mapping.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This CTFd identity is already assigned to another team.",
        )

    recent_handoffs = db.scalar(
        select(func.count(CtfdSsoGrant.id))
        .join(CtfdUserMapping, CtfdUserMapping.id == CtfdSsoGrant.user_mapping_id)
        .where(
            CtfdUserMapping.user_id == user.id,
            CtfdSsoGrant.created_at >= utcnow() - HANDOFF_WINDOW,
        )
    )
    if int(recent_handoffs or 0) >= MAX_HANDOFFS_PER_WINDOW:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many CTF sign-in attempts. Try again shortly.",
            headers={"Retry-After": "600"},
        )

    token = generate_token()
    expires_at = utcnow() + timedelta(seconds=settings.ctfd_handoff_ttl_seconds)
    db.add(
        CtfdSsoGrant(
            user_mapping_id=user_mapping.id,
            team_mapping_id=team_mapping.id,
            token_digest=digest_token(token),
            expires_at=expires_at,
        )
    )
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="ctfd.sso.issued",
            target_id=str(user_mapping.id),
        )
    )
    db.commit()
    return CtfdHandoffResponse(
        post_url=f"{ctfd_url}/plugins/techgaule/sso",
        token=token,
        expires_at=expires_at,
    )


@router.post(
    "/sso/consume",
    response_model=CtfdConsumedIdentity,
    dependencies=[Depends(_require_integration_key)],
)
def consume_ctfd_handoff(
    payload: CtfdConsumeRequest,
    db: Session = Depends(get_db),
) -> CtfdConsumedIdentity:
    now = utcnow()
    grant_id = db.execute(
        update(CtfdSsoGrant)
        .where(
            CtfdSsoGrant.token_digest == digest_token(payload.token),
            CtfdSsoGrant.consumed_at.is_(None),
            CtfdSsoGrant.expires_at > now,
        )
        .values(consumed_at=now)
        .returning(CtfdSsoGrant.id)
    ).scalar_one_or_none()
    if grant_id is None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired handoff.")
    db.commit()

    grant = db.get(CtfdSsoGrant, grant_id)
    user_mapping = db.get(CtfdUserMapping, grant.user_mapping_id) if grant else None
    team_mapping = db.get(CtfdTeamMapping, grant.team_mapping_id) if grant else None
    user = db.get(User, user_mapping.user_id) if user_mapping else None
    if (
        grant is None
        or user_mapping is None
        or team_mapping is None
        or user is None
        or user_mapping.team_mapping_id != team_mapping.id
        or user.status != "active"
        or user.email_verified_at is None
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CTFd access is not available.")
    active, team_name, is_captain = _active_mapping(db, user, team_mapping)
    if not active or team_name is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CTFd access is not available.")
    if team_mapping.team_id is not None and team_mapping.ctfd_team_id is None and not is_captain:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CTFd access is not available.")

    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="ctfd.sso.consumed",
            target_id=str(user_mapping.id),
        )
    )
    db.commit()
    return CtfdConsumedIdentity(
        subject=user_mapping.id,
        name=user.username,
        email=user.email,
        team_subject=team_mapping.id,
        team_name=team_name,
        is_captain=is_captain,
    )


@router.post(
    "/sso/link",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(_require_integration_key)],
)
def link_ctfd_identity(
    payload: CtfdLinkRequest,
    db: Session = Depends(get_db),
) -> None:
    user_mapping = db.scalar(
        select(CtfdUserMapping)
        .where(CtfdUserMapping.id == payload.ctfd_subject)
        .with_for_update()
    )
    team_mapping = db.scalar(
        select(CtfdTeamMapping)
        .where(CtfdTeamMapping.id == payload.ctfd_team_subject)
        .with_for_update()
    )
    if (
        user_mapping is None
        or team_mapping is None
        or user_mapping.team_mapping_id != team_mapping.id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CTFd mapping not found.")
    if user_mapping.ctfd_user_id not in {None, payload.ctfd_user_id}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="CTFd identity is already linked.")
    if team_mapping.ctfd_team_id not in {None, payload.ctfd_team_id}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="CTFd team is already linked.")

    newly_linked = (
        user_mapping.ctfd_user_id is None or team_mapping.ctfd_team_id is None
    )
    user_mapping.ctfd_user_id = payload.ctfd_user_id
    team_mapping.ctfd_team_id = payload.ctfd_team_id
    if newly_linked:
        db.add(
            AuditLog(
                actor_user_id=user_mapping.user_id,
                event_type="ctfd.identity.linked",
                target_id=str(user_mapping.id),
            )
        )
    db.commit()


@router.post(
    "/sso/status",
    response_model=CtfdStatusResponse,
    dependencies=[Depends(_require_integration_key)],
)
def get_ctfd_identity_status(
    payload: CtfdStatusRequest,
    db: Session = Depends(get_db),
) -> CtfdStatusResponse:
    user_mapping = db.get(CtfdUserMapping, payload.ctfd_subject)
    if (
        user_mapping is None
        or user_mapping.ctfd_user_id != payload.ctfd_user_id
        or user_mapping.team_mapping_id is None
    ):
        return CtfdStatusResponse(active=False)
    user = db.get(User, user_mapping.user_id)
    team_mapping = db.get(CtfdTeamMapping, user_mapping.team_mapping_id)
    if user is None or team_mapping is None:
        return {"active": False}
    active, _, _ = _active_mapping(db, user, team_mapping)
    if team_mapping.solo_user_id is not None:
        captain_ctfd_id = db.scalar(
            select(CtfdUserMapping.ctfd_user_id).where(
                CtfdUserMapping.user_id == team_mapping.solo_user_id,
                CtfdUserMapping.team_mapping_id == team_mapping.id,
            )
        )
    elif team_mapping.team_id is not None:
        captain_ctfd_id = db.scalar(
            select(CtfdUserMapping.ctfd_user_id)
            .join(TeamMember, TeamMember.user_id == CtfdUserMapping.user_id)
            .join(User, User.id == TeamMember.user_id)
            .join(Role, Role.id == TeamMember.role_id)
            .join(Team, Team.id == TeamMember.team_id)
            .join(
                OrganizationMember,
                (OrganizationMember.organization_id == Team.organization_id)
                & (OrganizationMember.user_id == TeamMember.user_id),
            )
            .where(
                TeamMember.team_id == team_mapping.team_id,
                TeamMember.status == "active",
                User.status == "active",
                User.email_verified_at.is_not(None),
                OrganizationMember.status == "active",
                Role.scope == "team",
                Role.name == "captain",
                CtfdUserMapping.team_mapping_id == team_mapping.id,
            )
            .limit(1)
        )
    else:
        captain_ctfd_id = None
    return CtfdStatusResponse(
        active=(
            active
            and user.status == "active"
            and user.email_verified_at is not None
            and team_mapping.ctfd_team_id == payload.ctfd_team_id
        ),
        captain_id=captain_ctfd_id,
    )
