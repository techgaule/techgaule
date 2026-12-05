from datetime import datetime, timedelta, timezone
import hmac
import math
from pathlib import PurePosixPath
from typing import Literal
from urllib.parse import urlsplit
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.dependencies import get_current_user, require_csrf, require_platform_permission
from app.models import (
    AuditLog,
    CtfdSsoGrant,
    CtfdChallengeAttempt,
    CtfdTeamMapping,
    CtfdUserMapping,
    ChallengeDraft,
    Organization,
    OrganizationMember,
    Role,
    Team,
    TeamMember,
    User,
    utcnow,
)
from app.schemas import (
    CtfdAggregateStatistics,
    CtfdAggregateStatisticsResponse,
    CtfdAttemptRequest,
    CtfdAttemptResponse,
    CtfdChallengeDetail,
    CtfdChallengeFile,
    CtfdChallengeHint,
    CtfdChallengePage,
    CtfdHintResponse,
    CtfdPersonalStatistics,
    CtfdPersonalStatisticsResponse,
    CtfdStatisticsStatus,
    CtfdWalkthroughResponse,
    is_valid_challenge_flag,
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
from app.services.ctfd import CtfdIntegrationClient
from app.services.ctfd_publisher import CtfdAdminClient
from app.modules.ctf.challenges import challenge_summary
from app.modules.ctf.contracts import CtfdIdentity
from app.modules.ctf.statistics import (
    aggregate_statistics,
    admin_statistics_cache,
    load_personal_statistics,
    personal_statistics_cache,
)
from app.security import digest_token, generate_token

router = APIRouter(prefix="/ctfd", tags=["CTFd integration"])
MAX_HANDOFFS_PER_WINDOW = 10
HANDOFF_WINDOW = timedelta(minutes=10)
CTFD_ATTEMPT_WINDOW = timedelta(minutes=1)
CTFD_ATTEMPT_LIMIT = 5


def _personal_statistics_cache_key(user: User, identity: CtfdIdentity) -> str:
    return f"user:{user.id}:{identity['ctfd_user_id']}:{identity['ctfd_team_id']}"


def get_ctfd_client(
    settings: Settings = Depends(get_settings),
) -> CtfdIntegrationClient:
    return CtfdIntegrationClient(settings)


def get_ctfd_admin_client(
    settings: Settings = Depends(get_settings),
) -> CtfdAdminClient:
    return CtfdAdminClient(settings)


def _challenge_identity(
    user: User,
    db: Session,
) -> CtfdIdentity:
    _require_verified_user(user)
    mapping = db.scalar(
        select(CtfdUserMapping).where(CtfdUserMapping.user_id == user.id)
    )
    team_mapping = (
        db.get(CtfdTeamMapping, mapping.team_mapping_id)
        if mapping is not None
        else None
    )
    if (
        mapping is None
        or mapping.ctfd_user_id is None
        or team_mapping is None
        or team_mapping.ctfd_team_id is None
        or not _active_mapping(db, user, team_mapping)[0]
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Open CTF practice to link an active CTFd identity first.",
        )
    return {
        "ctfd_subject": mapping.id,
        "ctfd_user_id": mapping.ctfd_user_id,
        "ctfd_team_id": team_mapping.ctfd_team_id,
    }


def _challenge_payload(
    client: CtfdIntegrationClient,
    identity: CtfdIdentity,
    challenge_id: int,
) -> dict:
    data = client.request_json(
        "/plugins/techgaule/challenges/detail",
        {**identity, "challenge_id": challenge_id},
    )
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid challenge.",
        )
    return data


@router.get("/challenges", response_model=CtfdChallengePage)
def list_ctfd_challenges(
    q: str = Query(default="", max_length=120),
    category: str = Query(default="", max_length=120),
    difficulty: str = Query(default="", max_length=40),
    challenge_status: Literal["all", "solved", "unsolved"] = Query(
        default="all",
        alias="status",
    ),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=12, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> CtfdChallengePage:
    identity = _challenge_identity(user, db)
    raw = client.request_json(
        "/plugins/techgaule/challenges/list",
        {**identity, "q": q.strip()},
    )
    if not isinstance(raw, list):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid challenge list.",
        )
    items = [challenge_summary(item) for item in raw]
    categories = sorted({item.category for item in items if item.category})
    difficulties = sorted(
        {item.difficulty for item in items if item.difficulty},
        key=str.casefold,
    )
    if any(item.difficulty is None for item in items):
        difficulties.append("Unrated")
    if category:
        items = [item for item in items if item.category.casefold() == category.casefold()]
    if difficulty:
        if difficulty.casefold() == "unrated":
            items = [item for item in items if item.difficulty is None]
        else:
            items = [
                item
                for item in items
                if item.difficulty is not None
                and item.difficulty.casefold() == difficulty.casefold()
            ]
    if challenge_status == "solved":
        items = [item for item in items if item.solved_by_me]
    elif challenge_status == "unsolved":
        items = [item for item in items if not item.solved_by_me]
    total = len(items)
    pages = math.ceil(total / per_page) if total else 0
    start = (page - 1) * per_page
    return CtfdChallengePage(
        items=items[start:start + per_page],
        page=page,
        per_page=per_page,
        total=total,
        pages=pages,
        categories=categories,
        difficulties=difficulties,
    )


@router.get(
    "/statistics/me",
    response_model=CtfdPersonalStatisticsResponse,
)
def personal_ctfd_statistics(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> CtfdPersonalStatisticsResponse:
    try:
        identity = _challenge_identity(user, db)
    except HTTPException as error:
        if error.status_code != status.HTTP_409_CONFLICT:
            raise
        return CtfdPersonalStatisticsResponse(
            status=CtfdStatisticsStatus.UNAVAILABLE,
            fetched_at=None,
            message="Open CTF practice and link your account to view personal statistics.",
            statistics=None,
        )

    cached = personal_statistics_cache.get_or_load(
        _personal_statistics_cache_key(user, identity),
        lambda: load_personal_statistics(client, identity),
    )
    return CtfdPersonalStatisticsResponse(
        status=CtfdStatisticsStatus.STALE if cached.stale else CtfdStatisticsStatus.AVAILABLE,
        fetched_at=datetime.fromtimestamp(cached.fetched_at, timezone.utc),
        message=(
            "CTFd is temporarily unavailable; showing recently cached statistics."
            if cached.stale
            else None
        ),
        statistics=CtfdPersonalStatistics.model_validate(cached.value),
    )


@router.get(
    "/statistics/admin",
    response_model=CtfdAggregateStatisticsResponse,
)
def aggregate_ctfd_statistics(
    user: User = Depends(require_platform_permission("platform.admin")),
    client: CtfdAdminClient = Depends(get_ctfd_admin_client),
) -> CtfdAggregateStatisticsResponse:
    cached = admin_statistics_cache.get_or_load(
        "aggregate",
        lambda: aggregate_statistics(client),
    )
    return CtfdAggregateStatisticsResponse(
        status=CtfdStatisticsStatus.STALE if cached.stale else CtfdStatisticsStatus.AVAILABLE,
        fetched_at=datetime.fromtimestamp(cached.fetched_at, timezone.utc),
        message=(
            "CTFd is temporarily unavailable; showing recently cached statistics."
            if cached.stale
            else None
        ),
        statistics=CtfdAggregateStatistics.model_validate(cached.value),
    )


@router.get("/challenges/{challenge_id}", response_model=CtfdChallengeDetail)
def get_ctfd_challenge(
    challenge_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> CtfdChallengeDetail:
    if challenge_id <= 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge not found.")
    identity = _challenge_identity(user, db)
    data = _challenge_payload(client, identity, challenge_id)
    summary = challenge_summary(data)
    if summary.id != challenge_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid challenge.",
        )
    files_raw = data.get("files", [])
    hints_raw = data.get("hints", [])
    if not isinstance(files_raw, list) or not isinstance(hints_raw, list):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid challenge details.",
        )
    files = []
    for index, file_location in enumerate(files_raw):
        if not isinstance(file_location, str):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid attachment.",
            )
        file_path = urlsplit(file_location).path
        files.append(
            CtfdChallengeFile(
                index=index,
                name=PurePosixPath(file_path).name or f"Attachment {index + 1}",
            )
        )
    hints = []
    for hint in hints_raw:
        if not isinstance(hint, dict):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid hint.",
            )
        try:
            hints.append(
                CtfdChallengeHint(
                    id=int(hint["id"]),
                    title=str(hint.get("title") or "Hint"),
                    cost=int(hint.get("cost") or 0),
                    content=None,
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd returned an invalid hint.",
            ) from error
    try:
        description = data.get("description")
        if not isinstance(description, str):
            description = ""
        attempts = data.get("attempts")
        return CtfdChallengeDetail(
            **summary.model_dump(),
            description=description,
            files=files,
            hints=hints,
            attempts=int(attempts) if attempts is not None else None,
        )
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid challenge details.",
        ) from error


@router.get(
    "/challenges/{challenge_id}/walkthrough",
    response_model=CtfdWalkthroughResponse,
)
def get_ctfd_challenge_walkthrough(
    challenge_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> CtfdWalkthroughResponse:
    if challenge_id <= 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Walkthrough not found.")
    identity = _challenge_identity(user, db)
    solved = client.request_json(
        "/plugins/techgaule/challenges/solved",
        {**identity, "challenge_id": challenge_id},
    )
    if isinstance(solved, dict) and solved.get("solved") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solve this challenge to unlock its walkthrough.",
        )
    if not isinstance(solved, dict) or solved.get("solved") is not True:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd could not verify the challenge solve.",
        )

    draft = db.scalar(
        select(ChallengeDraft).where(
            ChallengeDraft.ctfd_challenge_id == challenge_id,
            ChallengeDraft.status == "published",
        )
    )
    if draft is None or not draft.walkthrough_markdown.strip():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Walkthrough not found.")
    return CtfdWalkthroughResponse(
        challenge_id=challenge_id,
        markdown=draft.walkthrough_markdown,
    )


def _reserve_ctfd_attempt(db: Session, user: User, challenge_id: int) -> None:
    now = utcnow()
    cutoff = now - CTFD_ATTEMPT_WINDOW
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    db.execute(
        delete(CtfdChallengeAttempt).where(CtfdChallengeAttempt.created_at < cutoff)
    )
    recent_attempts = db.scalar(
        select(func.count(CtfdChallengeAttempt.id)).where(
            CtfdChallengeAttempt.user_id == user.id,
            CtfdChallengeAttempt.challenge_id == challenge_id,
            CtfdChallengeAttempt.created_at >= cutoff,
        )
    ) or 0
    if recent_attempts >= CTFD_ATTEMPT_LIMIT:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Limit reached: five flag attempts per challenge per minute.",
            headers={"Retry-After": "60"},
        )
    db.add(CtfdChallengeAttempt(user_id=user.id, challenge_id=challenge_id, created_at=now))
    db.commit()


@router.post(
    "/challenges/attempt",
    response_model=CtfdAttemptResponse,
    dependencies=[Depends(require_csrf)],
)
def submit_ctfd_flag(
    payload: CtfdAttemptRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> CtfdAttemptResponse:
    identity = _challenge_identity(user, db)
    if len(payload.submission) > 4096 or not is_valid_challenge_flag(payload.submission):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Flag must match the TechGaule{...} format and be at most 4096 characters.",
        )
    _reserve_ctfd_attempt(db, user, payload.challenge_id)
    data = client.request_json(
        "/plugins/techgaule/challenges/attempt",
        {
            **identity,
            "challenge_id": payload.challenge_id,
            "submission": payload.submission,
        },
    )
    result = data.get("status") if isinstance(data, dict) else None
    allowed = {
        "correct",
        "incorrect",
        "already_solved",
        "ratelimited",
        "paused",
        "partial",
    }
    if result == "correct":
        personal_statistics_cache.invalidate(
            _personal_statistics_cache_key(user, identity)
        )
    return CtfdAttemptResponse(
        status=result if isinstance(result, str) and result in allowed else "unknown"
    )


@router.post(
    "/challenges/{challenge_id}/hints/{hint_id}/unlock",
    response_model=CtfdHintResponse,
    dependencies=[Depends(require_csrf)],
)
def unlock_ctfd_hint(
    challenge_id: int,
    hint_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> CtfdHintResponse:
    if challenge_id <= 0 or hint_id <= 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hint not found.")
    identity = _challenge_identity(user, db)
    data = client.request_json(
        "/plugins/techgaule/challenges/hints/unlock",
        {**identity, "challenge_id": challenge_id, "hint_id": hint_id},
    )
    if (
        not isinstance(data, dict)
        or data.get("id") != hint_id
        or not isinstance(data.get("content"), str)
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid hint.",
        )
    try:
        return CtfdHintResponse(
            id=int(data["id"]),
            title=str(data.get("title") or "Hint"),
            cost=int(data.get("cost") or 0),
            content=data["content"],
        )
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid hint.",
        ) from error


@router.get("/challenges/{challenge_id}/files/{file_index}")
def download_ctfd_attachment(
    challenge_id: int,
    file_index: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: CtfdIntegrationClient = Depends(get_ctfd_client),
) -> Response:
    if challenge_id <= 0 or file_index < 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    identity = _challenge_identity(user, db)
    data = _challenge_payload(client, identity, challenge_id)
    if data.get("id") != challenge_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid challenge.",
        )
    files = data.get("files")
    if not isinstance(files, list) or file_index >= len(files):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    file_location = files[file_index]
    if not isinstance(file_location, str):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned an invalid attachment.",
        )
    content, filename, content_type = client.open_attachment(file_location)
    return StreamingResponse(
        content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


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

    conflicting_user = db.scalar(
        select(CtfdUserMapping.id).where(
            CtfdUserMapping.ctfd_user_id == payload.ctfd_user_id,
            CtfdUserMapping.id != user_mapping.id,
        )
    )
    conflicting_team = db.scalar(
        select(CtfdTeamMapping.id).where(
            CtfdTeamMapping.ctfd_team_id == payload.ctfd_team_id,
            CtfdTeamMapping.id != team_mapping.id,
        )
    )
    if conflicting_user is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="CTFd identity is already linked.")
    if conflicting_team is not None:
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
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="CTFd identity or team is already linked.",
        ) from error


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
