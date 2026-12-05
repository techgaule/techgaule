from __future__ import annotations

from datetime import timedelta, timezone
from pathlib import Path
import re
from typing import Literal
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.dependencies import get_current_user, has_platform_permission, require_csrf
from app.models import (
    AuditLog,
    ChallengeDraft,
    ChallengeDraftAttachment,
    ChallengePublishAttempt,
    ChallengeReview,
    User,
    utcnow,
)
from app.schemas import (
    ChallengeCapabilities,
    ChallengeAdminListResponse,
    ChallengeAdminSummary,
    ChallengeAuditEventResponse,
    ChallengeDraftAttachmentResponse,
    ChallengeDraftCreate,
    ChallengeDraftResponse,
    ChallengeDraftUpdate,
    ChallengePublishAttemptResponse,
    ChallengePublishReconciliation,
    ChallengeReviewCreate,
    ChallengeReviewResponse,
    CtfdChallengeVerification,
    is_valid_challenge_flag,
)
from app.services.challenge_content import (
    MAX_CHALLENGE_ATTACHMENT_BYTES,
    MAX_CHALLENGE_DRAFT_ATTACHMENTS,
    MAX_CHALLENGE_DRAFT_TOTAL_ATTACHMENT_BYTES,
    decrypt_flag,
    encrypt_flag,
    render_safe_markdown,
    validate_attachment,
)
from app.services.ctfd_publisher import CtfdAdminClient


router = APIRouter(prefix="/challenge-management", tags=["challenge management"])
STORAGE_KEY_PATTERN = re.compile(r"^[0-9a-f]{32}\.bin$")
EDITABLE_STATUSES = {"draft", "changes_requested"}
PUBLISH_RECOVERY_GRACE_PERIOD = timedelta(minutes=5)


def _is_publish_attempt_stale(attempt: ChallengePublishAttempt) -> bool:
    last_active_at = attempt.updated_at or attempt.created_at
    if last_active_at.tzinfo is None:
        last_active_at = last_active_at.replace(tzinfo=timezone.utc)
    return utcnow() - last_active_at >= PUBLISH_RECOVERY_GRACE_PERIOD


def _has_permission(db: Session, user_id: uuid.UUID, permission_key: str) -> bool:
    return has_platform_permission(db, user_id, permission_key)


def _require_permission(db: Session, user: User, permission_key: str) -> None:
    if not _has_permission(db, user.id, permission_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions.",
        )


def get_ctfd_admin_client(settings: Settings = Depends(get_settings)) -> CtfdAdminClient:
    return CtfdAdminClient(settings)


def _draft_response(db: Session, draft: ChallengeDraft, viewer: User) -> ChallengeDraftResponse:
    reviews = db.scalars(
        select(ChallengeReview)
        .where(ChallengeReview.draft_id == draft.id)
        .order_by(ChallengeReview.created_at, ChallengeReview.id)
    ).all()
    attachments = db.scalars(
        select(ChallengeDraftAttachment)
        .where(ChallengeDraftAttachment.draft_id == draft.id)
        .order_by(ChallengeDraftAttachment.created_at, ChallengeDraftAttachment.id)
    ).all()
    publish_attempts = db.scalars(
        select(ChallengePublishAttempt)
        .where(ChallengePublishAttempt.draft_id == draft.id)
        .order_by(ChallengePublishAttempt.attempt_number)
    ).all()
    audit_events = db.scalars(
        select(AuditLog)
        .where(AuditLog.target_id == str(draft.id))
        .order_by(AuditLog.created_at, AuditLog.id)
    ).all()
    can_publish = _has_permission(db, viewer.id, "challenges.publish")
    latest_attempt = publish_attempts[-1] if publish_attempts else None
    return ChallengeDraftResponse(
        id=draft.id,
        title=draft.title,
        short_description=draft.short_description,
        category=draft.category,
        difficulty=draft.difficulty,
        description_markdown=draft.description_markdown,
        description_html=render_safe_markdown(draft.description_markdown),
        walkthrough_markdown=draft.walkthrough_markdown,
        learning_objectives=draft.learning_objectives,
        prerequisites=draft.prerequisites,
        challenge_type=draft.challenge_type,
        point_value=draft.point_value,
        author_id=draft.author_id,
        reviewer_id=draft.reviewer_id,
        status=draft.status,
        publish_status=draft.publish_status,
        publish_error_code=draft.publish_error_code,
        has_flag=draft.flag_ciphertext is not None,
        ctfd_challenge_id=draft.ctfd_challenge_id,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
        published_at=draft.published_at,
        can_edit=(
            draft.author_id == viewer.id
            and draft.status in EDITABLE_STATUSES
            and _has_permission(db, viewer.id, "challenges.author")
        ),
        can_review=(
            draft.author_id != viewer.id
            and _has_permission(db, viewer.id, "challenges.review")
        ),
        can_publish=can_publish,
        can_retry_publish=(
            can_publish
            and draft.status == "publishing_failed"
            and draft.publish_error_code == "ctfd_publish_failed"
            and draft.ctfd_challenge_id is not None
        ),
        can_recover_publish=(
            can_publish
            and draft.status == "publishing"
            and latest_attempt is not None
            and latest_attempt.outcome == "in_progress"
            and _is_publish_attempt_stale(latest_attempt)
        ),
        can_reconcile_publish=(
            can_publish
            and draft.status == "reconciliation_required"
            and draft.ctfd_challenge_id is None
        ),
        publish_attempts=[
            ChallengePublishAttemptResponse(
                id=attempt.id,
                actor_user_id=attempt.actor_user_id,
                attempt_number=attempt.attempt_number,
                outcome=attempt.outcome,
                error_code=attempt.error_code,
                ctfd_challenge_id=attempt.ctfd_challenge_id,
                created_at=attempt.created_at,
                completed_at=attempt.completed_at,
            )
            for attempt in publish_attempts
        ],
        audit_events=[
            ChallengeAuditEventResponse(
                id=event.id,
                actor_user_id=event.actor_user_id,
                event_type=event.event_type,
                created_at=event.created_at,
            )
            for event in audit_events
        ],
        reviews=[
            ChallengeReviewResponse(
                id=review.id,
                reviewer_id=review.reviewer_id,
                decision=review.decision,
                comment=review.comment,
                created_at=review.created_at,
            )
            for review in reviews
        ],
        attachments=[
            ChallengeDraftAttachmentResponse(
                id=attachment.id,
                original_filename=attachment.original_filename,
                media_type=attachment.media_type,
                size_bytes=attachment.size_bytes,
                sha256=attachment.sha256,
                created_at=attachment.created_at,
            )
            for attachment in attachments
        ],
    )


def _get_draft(
    db: Session,
    draft_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> ChallengeDraft:
    statement = select(ChallengeDraft).where(ChallengeDraft.id == draft_id)
    if for_update:
        statement = statement.with_for_update()
    draft = db.scalar(statement)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge draft not found.")
    return draft


def _require_author(db: Session, user: User, draft: ChallengeDraft) -> None:
    _require_permission(db, user, "challenges.author")
    if draft.author_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge draft not found.")


def _require_view_access(db: Session, user: User, draft: ChallengeDraft) -> None:
    if draft.author_id == user.id and _has_permission(db, user.id, "challenges.author"):
        return
    if _has_permission(db, user.id, "challenges.review"):
        return
    if _has_permission(db, user.id, "challenges.publish"):
        return
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge draft not found.")


def _draft_storage_path(settings: Settings, storage_key: str):
    if not STORAGE_KEY_PATTERN.fullmatch(storage_key):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Challenge attachment metadata is invalid.",
        )
    storage_dir = Path(settings.challenge_draft_storage_dir)
    path = storage_dir / storage_key
    if path.is_symlink() or path.parent.resolve() != storage_dir.resolve():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Challenge attachment storage is invalid.",
        )
    return path


@router.get("/capabilities", response_model=ChallengeCapabilities)
def capabilities(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeCapabilities:
    return ChallengeCapabilities(
        can_author=_has_permission(db, user.id, "challenges.author"),
        can_review=_has_permission(db, user.id, "challenges.review"),
        can_publish=_has_permission(db, user.id, "challenges.publish"),
    )


@router.get("/admin/summary", response_model=ChallengeAdminSummary)
def admin_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeAdminSummary:
    _require_permission(db, user, "challenges.publish")
    counts = dict(
        db.execute(
            select(ChallengeDraft.status, func.count())
            .group_by(ChallengeDraft.status)
        ).all()
    )
    return ChallengeAdminSummary(
        drafts=counts.get("draft", 0) + counts.get("changes_requested", 0),
        pending_reviews=counts.get("in_review", 0),
        approved=counts.get("approved", 0),
        rejected=counts.get("rejected", 0),
        publishing=counts.get("publishing", 0),
        published=counts.get("published", 0),
        publishing_failures=counts.get("publishing_failed", 0),
        reconciliation_required=counts.get("reconciliation_required", 0),
        archived=counts.get("archived", 0),
    )


@router.get("/admin/challenges", response_model=ChallengeAdminListResponse)
def admin_challenge_list(
    search: str | None = Query(default=None, max_length=120),
    challenge_status: Literal[
        "draft",
        "in_review",
        "changes_requested",
        "approved",
        "rejected",
        "publishing",
        "publishing_failed",
        "reconciliation_required",
        "published",
        "archived",
    ]
    | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeAdminListResponse:
    _require_permission(db, user, "challenges.publish")
    filters = []
    if challenge_status is not None:
        filters.append(ChallengeDraft.status == challenge_status)
    if search and search.strip():
        escaped_search = search.strip().replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped_search}%"
        filters.append(
            or_(
                ChallengeDraft.title.ilike(pattern, escape="\\"),
                ChallengeDraft.category.ilike(pattern, escape="\\"),
                ChallengeDraft.short_description.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(
        select(func.count()).select_from(ChallengeDraft).where(*filters)
    ) or 0
    drafts = db.scalars(
        select(ChallengeDraft)
        .where(*filters)
        .order_by(ChallengeDraft.updated_at.desc(), ChallengeDraft.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ChallengeAdminListResponse(
        items=[_draft_response(db, draft, user) for draft in drafts],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/challenges/{draft_id}", response_model=ChallengeDraftResponse)
def admin_challenge_detail(
    draft_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.publish")
    return _draft_response(db, _get_draft(db, draft_id), user)


@router.get("/drafts", response_model=list[ChallengeDraftResponse])
def list_drafts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChallengeDraftResponse]:
    _require_permission(db, user, "challenges.author")
    drafts = db.scalars(
        select(ChallengeDraft)
        .where(ChallengeDraft.author_id == user.id)
        .order_by(ChallengeDraft.updated_at.desc(), ChallengeDraft.id)
    ).all()
    return [_draft_response(db, draft, user) for draft in drafts]


@router.get("/reviews", response_model=list[ChallengeDraftResponse])
def review_queue(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChallengeDraftResponse]:
    _require_permission(db, user, "challenges.review")
    drafts = db.scalars(
        select(ChallengeDraft)
        .where(
            ChallengeDraft.status == "in_review",
            ChallengeDraft.author_id != user.id,
        )
        .order_by(ChallengeDraft.updated_at, ChallengeDraft.id)
    ).all()
    return [_draft_response(db, draft, user) for draft in drafts]


@router.post("/drafts", response_model=ChallengeDraftResponse, status_code=status.HTTP_201_CREATED)
def create_draft(
    payload: ChallengeDraftCreate,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.author")
    draft = ChallengeDraft(
        title=payload.title,
        short_description=payload.short_description,
        category=payload.category,
        difficulty=payload.difficulty,
        description_markdown=payload.description_markdown,
        walkthrough_markdown=payload.walkthrough_markdown,
        learning_objectives=payload.learning_objectives,
        prerequisites=payload.prerequisites,
        challenge_type=payload.challenge_type,
        point_value=payload.point_value,
        flag_ciphertext=encrypt_flag(payload.flag, settings),
        author_id=user.id,
        status="draft",
        publish_status="not_started",
    )
    db.add(draft)
    db.flush()
    db.add(AuditLog(actor_user_id=user.id, event_type="challenge.draft_created", target_id=str(draft.id)))
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.get("/drafts/{draft_id}", response_model=ChallengeDraftResponse)
def get_draft(
    draft_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeDraftResponse:
    draft = _get_draft(db, draft_id)
    _require_view_access(db, user, draft)
    return _draft_response(db, draft, user)


@router.patch("/drafts/{draft_id}", response_model=ChallengeDraftResponse)
def update_draft(
    draft_id: uuid.UUID,
    payload: ChallengeDraftUpdate,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChallengeDraftResponse:
    draft = _get_draft(db, draft_id, for_update=True)
    _require_author(db, user, draft)
    if draft.status not in EDITABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or changes-requested challenges can be edited.",
        )
    updates = payload.model_dump(exclude_unset=True)
    flag = updates.pop("flag", None)
    for field, value in updates.items():
        setattr(draft, field, value)
    if flag is not None:
        draft.flag_ciphertext = encrypt_flag(flag, settings)
    db.add(AuditLog(actor_user_id=user.id, event_type="challenge.draft_updated", target_id=str(draft.id)))
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.post("/drafts/{draft_id}/submit", response_model=ChallengeDraftResponse)
def submit_for_review(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChallengeDraftResponse:
    draft = _get_draft(db, draft_id, for_update=True)
    _require_author(db, user, draft)
    if draft.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Challenge cannot be submitted from its current state.")
    if draft.flag_ciphertext is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A challenge flag is required before review.")
    if not is_valid_challenge_flag(decrypt_flag(draft.flag_ciphertext, settings)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Update the challenge flag to the TechGaule{...} format before review.",
        )
    if len(draft.walkthrough_markdown.strip()) < 10:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A solution walkthrough is required before review.",
        )
    draft.status = "in_review"
    draft.reviewer_id = None
    db.add(AuditLog(actor_user_id=user.id, event_type="challenge.submitted_for_review", target_id=str(draft.id)))
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.post("/drafts/{draft_id}/reviews", response_model=ChallengeDraftResponse)
def review_draft(
    draft_id: uuid.UUID,
    payload: ChallengeReviewCreate,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.review")
    draft = _get_draft(db, draft_id, for_update=True)
    if draft.status != "in_review":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only challenges in review can receive a decision.")
    if draft.author_id == user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authors cannot review their own challenges.")

    next_status = {
        "approved": "approved",
        "rejected": "rejected",
        "requested_changes": "changes_requested",
    }[payload.decision]
    draft.status = next_status
    draft.reviewer_id = user.id
    db.add(
        ChallengeReview(
            draft_id=draft.id,
            reviewer_id=user.id,
            decision=payload.decision,
            comment=payload.comment,
        )
    )
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type=f"challenge.review_{payload.decision}",
            target_id=str(draft.id),
        )
    )
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.post(
    "/drafts/{draft_id}/attachments",
    response_model=ChallengeDraftAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_draft_attachment(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChallengeDraftAttachmentResponse:
    draft = _get_draft(db, draft_id, for_update=True)
    _require_author(db, user, draft)
    if draft.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Attachments cannot be changed in this state.")
    existing_attachments = db.scalars(
        select(ChallengeDraftAttachment).where(ChallengeDraftAttachment.draft_id == draft.id)
    ).all()
    if len(existing_attachments) >= MAX_CHALLENGE_DRAFT_ATTACHMENTS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A challenge can have at most five attachments.",
        )
    content = await file.read(MAX_CHALLENGE_ATTACHMENT_BYTES + 1)
    validated = validate_attachment(file.filename or "", content)
    if (
        sum(attachment.size_bytes for attachment in existing_attachments) + len(content)
        > MAX_CHALLENGE_DRAFT_TOTAL_ATTACHMENT_BYTES
    ):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Challenge attachments may total at most 25 MiB.",
        )
    storage_key = f"{uuid.uuid4().hex}.bin"
    storage_dir = Path(settings.challenge_draft_storage_dir)
    path = _draft_storage_path(settings, storage_key)
    try:
        storage_dir.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stored_file:
            stored_file.write(content)
    except OSError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Challenge attachment storage is unavailable.",
        ) from error

    attachment = ChallengeDraftAttachment(
        draft_id=draft.id,
        storage_key=storage_key,
        original_filename=validated.filename,
        media_type=validated.media_type,
        size_bytes=len(content),
        sha256=validated.sha256_hex,
    )
    try:
        db.add(attachment)
        db.add(
            AuditLog(
                actor_user_id=user.id,
                event_type="challenge.attachment_added",
                target_id=str(draft.id),
            )
        )
        db.commit()
        db.refresh(attachment)
    except IntegrityError as error:
        db.rollback()
        path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The attachment could not be recorded.",
        ) from error
    return ChallengeDraftAttachmentResponse(
        id=attachment.id,
        original_filename=attachment.original_filename,
        media_type=attachment.media_type,
        size_bytes=attachment.size_bytes,
        sha256=attachment.sha256,
        created_at=attachment.created_at,
    )


@router.get("/drafts/{draft_id}/attachments/{attachment_id}/download")
def download_draft_attachment(
    draft_id: uuid.UUID,
    attachment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    draft = _get_draft(db, draft_id)
    _require_view_access(db, user, draft)
    attachment = db.scalar(
        select(ChallengeDraftAttachment).where(
            ChallengeDraftAttachment.id == attachment_id,
            ChallengeDraftAttachment.draft_id == draft.id,
        )
    )
    if attachment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    path = _draft_storage_path(settings, attachment.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    return FileResponse(
        path,
        filename=attachment.original_filename,
        media_type=attachment.media_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )


@router.delete("/drafts/{draft_id}/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft_attachment(
    draft_id: uuid.UUID,
    attachment_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    draft = _get_draft(db, draft_id, for_update=True)
    _require_author(db, user, draft)
    if draft.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Attachments cannot be changed in this state.")
    attachment = db.scalar(
        select(ChallengeDraftAttachment).where(
            ChallengeDraftAttachment.id == attachment_id,
            ChallengeDraftAttachment.draft_id == draft.id,
        )
    )
    if attachment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    path = _draft_storage_path(settings, attachment.storage_key)
    db.delete(attachment)
    db.add(AuditLog(actor_user_id=user.id, event_type="challenge.attachment_removed", target_id=str(draft.id)))
    db.commit()
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Attachment metadata was removed, but its stored file could not be deleted.",
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _publish_draft(
    draft_id: uuid.UUID,
    user: User,
    db: Session,
    settings: Settings,
    publisher: CtfdAdminClient,
    *,
    retry: bool,
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.publish")
    draft = _get_draft(db, draft_id)
    if draft.status == "published" and draft.publish_status == "published":
        return _draft_response(db, draft, user)
    if retry:
        if (
            draft.status != "publishing_failed"
            or draft.publish_error_code != "ctfd_publish_failed"
            or draft.ctfd_challenge_id is None
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This publishing failure cannot be retried safely; reconcile its CTFd outcome first.",
            )
        expected_status = "publishing_failed"
        expected_publish_status = "failed"
        claim_event = "challenge.publish_retry_started"
    else:
        if (
            draft.status != "approved"
            or draft.publish_status != "not_started"
            or draft.ctfd_challenge_id is not None
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only approved challenges that have not started publishing can be published.",
            )
        expected_status = "approved"
        expected_publish_status = "not_started"
        claim_event = "challenge.publish_started"
    if draft.flag_ciphertext is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The challenge flag is unavailable.")

    flag = decrypt_flag(draft.flag_ciphertext, settings)
    attachments = db.scalars(
        select(ChallengeDraftAttachment)
        .where(ChallengeDraftAttachment.draft_id == draft.id)
        .order_by(ChallengeDraftAttachment.created_at, ChallengeDraftAttachment.id)
    ).all()
    attachment_payloads = []
    for attachment in attachments:
        path = _draft_storage_path(settings, attachment.storage_key)
        if not path.is_file():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="A challenge attachment is missing from storage.",
            )
        try:
            content = path.read_bytes()
        except OSError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Challenge attachment storage is unavailable.",
            ) from error
        attachment_payloads.append((attachment, content))

    claim = (
        update(ChallengeDraft)
        .where(
            ChallengeDraft.id == draft.id,
            ChallengeDraft.status == expected_status,
            ChallengeDraft.publish_status == expected_publish_status,
        )
        .values(
            status="publishing",
            publish_status="pending",
            publish_started_at=utcnow(),
            publish_error_code=None,
        )
        .execution_options(synchronize_session=False)
    )
    if db.execute(claim).rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another publishing operation is active or the challenge state has changed.",
        )

    previous_attempt = db.scalar(
        select(func.max(ChallengePublishAttempt.attempt_number)).where(
            ChallengePublishAttempt.draft_id == draft.id
        )
    ) or 0
    attempt = ChallengePublishAttempt(
        draft_id=draft.id,
        actor_user_id=user.id,
        attempt_number=previous_attempt + 1,
        outcome="in_progress",
        ctfd_challenge_id=draft.ctfd_challenge_id,
    )
    draft.status = "publishing"
    draft.publish_status = "pending"
    draft.publish_started_at = utcnow()
    draft.publish_error_code = None
    db.add(attempt)
    db.add(AuditLog(actor_user_id=user.id, event_type=claim_event, target_id=str(draft.id)))
    db.commit()

    challenge_id = draft.ctfd_challenge_id
    try:
        if challenge_id is None:
            challenge_id = publisher.create_challenge(
                title=draft.title,
                description=render_safe_markdown(draft.description_markdown),
                category=draft.category,
                point_value=draft.point_value,
                challenge_type=draft.challenge_type,
            )
            saved_id = db.execute(
                update(ChallengeDraft)
                .where(
                    ChallengeDraft.id == draft.id,
                    ChallengeDraft.ctfd_challenge_id.is_(None),
                    ChallengeDraft.status.in_(
                        ("publishing", "reconciliation_required")
                    ),
                )
                .values(ctfd_challenge_id=challenge_id)
                .execution_options(synchronize_session=False)
            ).rowcount
            if saved_id != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Publishing moved to reconciliation; do not start another create operation.",
                )
            attempt.ctfd_challenge_id = challenge_id
            db.commit()
            db.refresh(draft)
            if draft.status != "publishing":
                recovered = db.execute(
                    update(ChallengeDraft)
                    .where(
                        ChallengeDraft.id == draft.id,
                        ChallengeDraft.status == "reconciliation_required",
                        ChallengeDraft.ctfd_challenge_id == challenge_id,
                    )
                    .values(
                        status="publishing_failed",
                        publish_status="failed",
                        publish_error_code="ctfd_publish_failed",
                    )
                    .execution_options(synchronize_session=False)
                ).rowcount
                if recovered == 1:
                    attempt.outcome = "failed"
                    attempt.error_code = "ctfd_publish_failed"
                    attempt.completed_at = utcnow()
                    event_type = "challenge.publish_late_ctfd_id_recorded"
                else:
                    event_type = "challenge.publish_late_ctfd_id_reconciliation"
                db.add(
                    AuditLog(
                        actor_user_id=user.id,
                        event_type=event_type,
                        target_id=str(draft.id),
                    )
                )
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A late CTFd response was recorded. An administrator must complete reconciliation before retrying.",
                )
        else:
            publisher.hide_challenge(challenge_id)

        publisher.add_static_flag(challenge_id, flag)
        publisher.add_difficulty_tag(challenge_id, draft.difficulty)
        for attachment, content in attachment_payloads:
            filename = Path(attachment.original_filename)
            stable_filename = (
                f"tg-{attachment.id.hex}-{filename.stem[:150]}"
                f"{filename.suffix[:16]}"
            )
            publisher.upload_attachment(
                challenge_id,
                filename=attachment.original_filename,
                content=content,
                media_type=attachment.media_type,
                location=f"tg-{draft.id.hex}/{stable_filename}",
            )
        publisher.set_challenge_visible(challenge_id)
        confirmation = publisher.get_challenge(challenge_id)
        if confirmation["state"] != "visible":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd did not confirm that the challenge is visible.",
            )
    except HTTPException as error:
        db.refresh(draft)
        if draft.status != "publishing":
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Publishing was moved to recovery. An administrator must reconcile its CTFd outcome.",
            ) from error
        known_challenge = draft.ctfd_challenge_id is not None
        error_code = "ctfd_publish_failed" if known_challenge else "ctfd_outcome_unknown"
        attempt.outcome = "failed" if known_challenge else "outcome_unknown"
        attempt.error_code = error_code
        attempt.ctfd_challenge_id = draft.ctfd_challenge_id
        attempt.completed_at = utcnow()
        failed_status = "publishing_failed" if known_challenge else "reconciliation_required"
        failed = db.execute(
            update(ChallengeDraft)
            .where(
                ChallengeDraft.id == draft.id,
                ChallengeDraft.status == "publishing",
                ChallengeDraft.publish_status == "pending",
            )
            .values(
                status=failed_status,
                publish_status="failed",
                publish_error_code=error_code,
            )
            .execution_options(synchronize_session=False)
        ).rowcount
        if failed != 1:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Publishing changed while its failure was being recorded. Reconcile the current CTFd outcome.",
            ) from error
        db.add(
            AuditLog(
                actor_user_id=user.id,
                event_type="challenge.publish_retry_failed" if retry else "challenge.publish_failed",
                target_id=str(draft.id),
            )
        )
        if not known_challenge:
            db.add(
                AuditLog(
                    actor_user_id=user.id,
                    event_type="challenge.publish_reconciliation_required",
                    target_id=str(draft.id),
                )
            )
        db.commit()
        detail = (
            "CTFd publishing failed. This challenge can be safely retried."
            if known_challenge
            else "CTFd did not confirm challenge creation. Reconcile CTFd before retrying to prevent duplicates."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        ) from error

    finalized = db.execute(
        update(ChallengeDraft)
        .where(
            ChallengeDraft.id == draft.id,
            ChallengeDraft.status == "publishing",
            ChallengeDraft.publish_status == "pending",
        )
        .values(
            status="published",
            publish_status="published",
            publish_error_code=None,
            published_at=utcnow(),
            flag_ciphertext=None,
        )
        .execution_options(synchronize_session=False)
    ).rowcount
    if finalized != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Publishing was moved to recovery before completion. Reconcile the CTFd outcome.",
        )

    attempt.outcome = "published"
    attempt.ctfd_challenge_id = challenge_id
    attempt.completed_at = utcnow()
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="challenge.publish_retry_succeeded" if retry else "challenge.published",
            target_id=str(draft.id),
        )
    )
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.post("/drafts/{draft_id}/publish", response_model=ChallengeDraftResponse)
def publish_draft(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    publisher: CtfdAdminClient = Depends(get_ctfd_admin_client),
) -> ChallengeDraftResponse:
    return _publish_draft(draft_id, user, db, settings, publisher, retry=False)


@router.post("/drafts/{draft_id}/publish/retry", response_model=ChallengeDraftResponse)
def retry_publish_draft(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    publisher: CtfdAdminClient = Depends(get_ctfd_admin_client),
) -> ChallengeDraftResponse:
    return _publish_draft(draft_id, user, db, settings, publisher, retry=True)


@router.post(
    "/drafts/{draft_id}/publish/recover-stale",
    response_model=ChallengeDraftResponse,
)
def recover_stale_publish(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.publish")
    draft = _get_draft(db, draft_id, for_update=True)
    attempt = db.scalar(
        select(ChallengePublishAttempt)
        .where(
            ChallengePublishAttempt.draft_id == draft.id,
            ChallengePublishAttempt.outcome == "in_progress",
        )
        .order_by(ChallengePublishAttempt.attempt_number.desc())
    )
    if (
        draft.status != "publishing"
        or draft.publish_status != "pending"
        or attempt is None
        or not _is_publish_attempt_stale(attempt)
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a publishing attempt inactive for at least five minutes can be recovered.",
        )

    known_challenge = draft.ctfd_challenge_id is not None
    recovered_status = "publishing_failed" if known_challenge else "reconciliation_required"
    error_code = "ctfd_publish_failed" if known_challenge else "ctfd_outcome_unknown"
    claimed = db.execute(
        update(ChallengeDraft)
        .where(
            ChallengeDraft.id == draft.id,
            ChallengeDraft.status == "publishing",
            ChallengeDraft.publish_status == "pending",
        )
        .values(
            status=recovered_status,
            publish_status="failed",
            publish_error_code=error_code,
        )
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The publishing state changed before recovery could be recorded.",
        )
    attempt.outcome = "failed" if known_challenge else "outcome_unknown"
    attempt.error_code = error_code
    attempt.completed_at = utcnow()
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type=(
                "challenge.publish_interrupted_recovered"
                if known_challenge
                else "challenge.publish_reconciliation_required"
            ),
            target_id=str(draft.id),
        )
    )
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.post(
    "/drafts/{draft_id}/publish/reconcile",
    response_model=ChallengeDraftResponse,
)
def reconcile_publish(
    draft_id: uuid.UUID,
    reconciliation: ChallengePublishReconciliation,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    publisher: CtfdAdminClient = Depends(get_ctfd_admin_client),
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.publish")
    draft = _get_draft(db, draft_id, for_update=True)
    if (
        draft.status != "reconciliation_required"
        or draft.publish_error_code != "ctfd_outcome_unknown"
        or draft.ctfd_challenge_id is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This challenge is not awaiting CTFd reconciliation.",
        )
    existing_draft = db.scalar(
        select(ChallengeDraft.id).where(
            ChallengeDraft.ctfd_challenge_id == reconciliation.ctfd_challenge_id
        )
    )
    if existing_draft is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That CTFd challenge ID is already linked to a TechGaule challenge.",
        )
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="challenge.publish_reconciliation_requested",
            target_id=str(draft.id),
        )
    )
    db.commit()
    try:
        metadata = publisher.get_challenge(reconciliation.ctfd_challenge_id)
    except HTTPException as error:
        db.add(
            AuditLog(
                actor_user_id=user.id,
                event_type="challenge.publish_reconciliation_failed",
                target_id=str(draft.id),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd could not confirm the proposed challenge ID. Leave this challenge in reconciliation and verify it manually.",
        ) from error

    if (
        metadata["name"] != draft.title
        or metadata["category"] != draft.category
        or metadata["value"] != draft.point_value
    ):
        db.add(
            AuditLog(
                actor_user_id=user.id,
                event_type="challenge.publish_reconciliation_failed",
                target_id=str(draft.id),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The proposed CTFd challenge metadata does not match. Do not retry creation; verify the unique match manually.",
        )

    bound = db.execute(
        update(ChallengeDraft)
        .where(
            ChallengeDraft.id == draft.id,
            ChallengeDraft.status == "reconciliation_required",
            ChallengeDraft.publish_error_code == "ctfd_outcome_unknown",
            ChallengeDraft.ctfd_challenge_id.is_(None),
        )
        .values(
            ctfd_challenge_id=reconciliation.ctfd_challenge_id,
            status="publishing_failed",
            publish_status="failed",
            publish_error_code="ctfd_publish_failed",
        )
        .execution_options(synchronize_session=False)
    ).rowcount
    if bound != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The challenge changed during reconciliation. Reload its status before continuing.",
        )
    attempt = db.scalar(
        select(ChallengePublishAttempt)
        .where(
            ChallengePublishAttempt.draft_id == draft.id,
            ChallengePublishAttempt.outcome == "outcome_unknown",
        )
        .order_by(ChallengePublishAttempt.attempt_number.desc())
    )
    if attempt is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Publishing history is missing; leave this challenge for manual operator review.",
        )
    attempt.ctfd_challenge_id = reconciliation.ctfd_challenge_id
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="challenge.publish_reconciled",
            target_id=str(draft.id),
        )
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        db.add(
            AuditLog(
                actor_user_id=user.id,
                event_type="challenge.publish_reconciliation_failed",
                target_id=str(draft.id),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That CTFd challenge ID is already linked. Leave this challenge in reconciliation.",
        ) from error
    db.refresh(draft)
    return _draft_response(db, draft, user)


@router.post(
    "/drafts/{draft_id}/verify-ctfd",
    response_model=CtfdChallengeVerification,
)
def verify_ctfd_challenge(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    publisher: CtfdAdminClient = Depends(get_ctfd_admin_client),
) -> CtfdChallengeVerification:
    _require_permission(db, user, "challenges.publish")
    draft = _get_draft(db, draft_id)
    if draft.ctfd_challenge_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="There is no confirmed CTFd challenge ID to verify.",
        )
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="challenge.ctfd_verification_requested",
            target_id=str(draft.id),
        )
    )
    db.commit()
    try:
        metadata = publisher.get_challenge(draft.ctfd_challenge_id)
    except HTTPException as error:
        db.add(
            AuditLog(
                actor_user_id=user.id,
                event_type="challenge.ctfd_verification_failed",
                target_id=str(draft.id),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd status could not be verified.",
        ) from error
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="challenge.ctfd_status_verified",
            target_id=str(draft.id),
        )
    )
    db.commit()
    return CtfdChallengeVerification(
        ctfd_challenge_id=metadata["id"],
        state=metadata["state"],
        verified_at=utcnow(),
        title=metadata["name"],
        category=metadata["category"],
        point_value=metadata["value"],
    )


@router.post("/drafts/{draft_id}/archive", response_model=ChallengeDraftResponse)
def archive_draft(
    draft_id: uuid.UUID,
    _: None = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChallengeDraftResponse:
    _require_permission(db, user, "challenges.publish")
    draft = db.scalar(
        select(ChallengeDraft).where(ChallengeDraft.id == draft_id).with_for_update()
    )
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Challenge draft not found.")
    if draft.status == "archived":
        return _draft_response(db, draft, user)
    if draft.status == "publishing" or (
        draft.publish_error_code == "ctfd_outcome_unknown"
        and draft.ctfd_challenge_id is None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A challenge with an uncertain publishing outcome must be reconciled before it can be archived.",
        )
    if draft.ctfd_challenge_id is not None:
        publisher = CtfdAdminClient(settings)
        try:
            publisher.hide_challenge(draft.ctfd_challenge_id)
            metadata = publisher.get_challenge(draft.ctfd_challenge_id)
            if metadata["state"] != "hidden":
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="CTFd did not confirm that the challenge is hidden.",
                )
        except HTTPException as error:
            db.add(
                AuditLog(
                    actor_user_id=user.id,
                    event_type="challenge.archive_failed",
                    target_id=str(draft.id),
                )
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CTFd could not confirm that the published challenge was hidden.",
            ) from error
    draft.status = "archived"
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="challenge.archived",
            target_id=str(draft.id),
        )
    )
    db.commit()
    db.refresh(draft)
    return _draft_response(db, draft, user)
