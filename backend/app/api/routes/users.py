import json
import secrets
import uuid
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes.auth import _user_response
from app.dependencies import CSRF_COOKIE, SESSION_COOKIE, get_current_session
from app.db import get_db
from app.dependencies import get_current_user, require_csrf
from app.models import (
    AuditLog,
    LearningPath,
    LearningEnrollment,
    LearningModule,
    LearningProgress,
    Notification,
    OrganizationMember,
    Role,
    User,
    UserSession,
    UserActivity,
    UserProfile,
    utcnow,
)
from app.config import get_settings

router = APIRouter(prefix="/users", tags=["users"])


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Resource not found.")


def _learning_path_payload(path: LearningPath) -> dict:
    return {
        "id": str(path.id),
        "slug": path.slug,
        "title": path.title,
        "description": path.description,
        "category": path.category,
        "difficulty": path.difficulty,
        "thumbnail": path.thumbnail,
    }


@router.get("/me/dashboard")
def user_dashboard(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    roles = db.scalars(
        select(Role.name)
        .join(OrganizationMember, OrganizationMember.role_id == Role.id)
        .where(OrganizationMember.user_id == user.id, Role.scope == "organization")
    ).all()
    return {
        "user": _user_response(db, user),
        "organization_count": len(roles),
        "organization_roles": roles,
        "learning_paths_enrolled": db.scalar(
            select(func.count(LearningEnrollment.id)).where(LearningEnrollment.user_id == user.id)
        ) or 0,
        "completed_learning_modules": db.scalar(
            select(func.count(LearningProgress.id))
            .join(LearningEnrollment, LearningEnrollment.id == LearningProgress.enrollment_id)
            .where(LearningEnrollment.user_id == user.id, LearningProgress.completed.is_(True))
        ) or 0,
        "challenge_status": "unavailable",
        "notice": "Challenge statistics will appear when CTFd integration is available.",
    }


@router.get("/me/dashboard/recent-activities")
def recent_activities(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    items = db.scalars(
        select(UserActivity)
        .where(UserActivity.user_id == user.id)
        .order_by(UserActivity.created_at.desc())
        .limit(8)
    ).all()
    return {
        "items": [
            {
                "id": str(item.id),
                "event_type": item.event_type,
                "description": item.description,
                "created_at": item.created_at,
            }
            for item in items
        ]
    }


@router.get("/me/learning-paths")
def learning_paths(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    paths = db.scalars(
        select(LearningPath).where(LearningPath.published.is_(True)).order_by(LearningPath.title)
    ).all()
    return {"items": [_learning_path_payload(path) for path in paths]}


@router.post("/me/learning-paths/{path_id}/enroll", status_code=status.HTTP_201_CREATED)
def enroll_learning_path(
    path_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    path = db.get(LearningPath, _uuid(path_id))
    if path is None or not path.published:
        raise HTTPException(status_code=404, detail="Learning path not found.")
    existing = db.scalar(
        select(LearningEnrollment).where(
            LearningEnrollment.user_id == user.id,
            LearningEnrollment.learning_path_id == path.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="You are already enrolled in this learning path.")

    enrollment = LearningEnrollment(user_id=user.id, learning_path_id=path.id)
    db.add(enrollment)
    db.flush()
    modules = db.scalars(
        select(LearningModule)
        .where(LearningModule.learning_path_id == path.id, LearningModule.published.is_(True))
        .order_by(LearningModule.position)
    ).all()
    for module in modules:
        db.add(LearningProgress(enrollment_id=enrollment.id, module_id=module.id))
    db.add(UserActivity(
        user_id=user.id,
        event_type="learning.enrolled",
        description=f"Enrolled in {path.title}",
        metadata_json=json.dumps({"learning_path_id": str(path.id)}),
    ))
    db.commit()
    db.refresh(enrollment)
    return {"id": str(enrollment.id), "learning_path_id": str(path.id)}


@router.get("/me/learning-enrollments")
def learning_enrollments(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    enrollments = db.scalars(
        select(LearningEnrollment)
        .where(LearningEnrollment.user_id == user.id)
        .order_by(LearningEnrollment.updated_at.desc())
    ).all()
    items = []
    for enrollment in enrollments:
        path = db.get(LearningPath, enrollment.learning_path_id)
        modules = db.scalars(
            select(LearningModule.id).where(
                LearningModule.learning_path_id == path.id,
                LearningModule.published.is_(True),
            )
        ).all()
        completed = db.scalar(
            select(func.count(LearningProgress.id))
            .where(
                LearningProgress.enrollment_id == enrollment.id,
                LearningProgress.completed.is_(True),
            )
        ) or 0
        total = len(modules)
        percent = round((completed / total) * 100) if total else 0
        items.append({
            "id": str(enrollment.id),
            "path": _learning_path_payload(path),
            "progress_percent": percent,
            "completed_modules": completed,
            "total_modules": total,
            "completed": completed == total and total > 0,
            "last_accessed_at": enrollment.last_accessed_at,
            "created_at": enrollment.created_at,
        })
    return {"items": items}


@router.patch("/me/learning-progress/{progress_id}")
def update_learning_progress(
    progress_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    completed = payload.get("completed")
    if not isinstance(completed, bool):
        raise HTTPException(status_code=422, detail="completed must be a boolean.")
    progress = db.get(LearningProgress, _uuid(progress_id))
    if progress is None:
        raise HTTPException(status_code=404, detail="Learning progress not found.")
    enrollment = db.get(LearningEnrollment, progress.enrollment_id)
    if enrollment is None or enrollment.user_id != user.id:
        raise HTTPException(status_code=404, detail="Learning progress not found.")
    module = db.get(LearningModule, progress.module_id)
    if (
        module is None
        or not module.published
        or module.learning_path_id != enrollment.learning_path_id
    ):
        raise HTTPException(status_code=404, detail="Learning progress not found.")

    now = utcnow()
    if progress.completed and not completed:
        raise HTTPException(status_code=409, detail="Completed modules cannot be marked incomplete.")
    if not progress.completed:
        progress.completed = completed
        progress.completed_at = now if completed else None
    else:
        progress.completed_at = progress.completed_at or now
    enrollment.last_accessed_at = utcnow()
    if completed:
        total = db.scalar(
            select(func.count(LearningModule.id)).where(
                LearningModule.learning_path_id == enrollment.learning_path_id,
                LearningModule.published.is_(True),
            )
        ) or 0
        completed_count = db.scalar(
            select(func.count(LearningProgress.id))
            .where(
                LearningProgress.enrollment_id == enrollment.id,
                LearningProgress.completed.is_(True),
            )
        ) or 0
        if total > 0 and completed_count == total:
            enrollment.completed_at = enrollment.completed_at or now
    db.add(UserActivity(
        user_id=user.id,
        event_type="learning.progress_updated",
        description="Updated learning module progress",
        metadata_json=json.dumps({"module_id": str(progress.module_id), "completed": completed}),
    ))
    db.commit()
    return {"id": str(progress.id), "completed": progress.completed}


@router.get("/me/activity")
def activity_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    event_type: str | None = Query(default=None, max_length=80),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    query = select(UserActivity).where(UserActivity.user_id == user.id)
    count_query = select(func.count(UserActivity.id)).where(UserActivity.user_id == user.id)
    if event_type:
        query = query.where(UserActivity.event_type == event_type)
        count_query = count_query.where(UserActivity.event_type == event_type)
    total = db.scalar(count_query) or 0
    items = db.scalars(
        query.order_by(UserActivity.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": str(item.id),
                "event_type": item.event_type,
                "description": item.description,
                "created_at": item.created_at,
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/me/notifications")
def notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    total = db.scalar(
        select(func.count(Notification.id)).where(Notification.user_id == user.id)
    ) or 0
    unread = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user.id,
            Notification.read_at.is_(None),
        )
    ) or 0
    items = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": str(item.id),
                "title": item.title,
                "message": item.message,
                "read_at": item.read_at,
                "created_at": item.created_at,
            }
            for item in items
        ],
        "total": total,
        "unread_count": unread,
        "page": page,
        "page_size": page_size,
    }


@router.patch("/me/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    notification = db.get(Notification, _uuid(notification_id))
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.commit()
    return {"id": str(notification.id), "read_at": notification.read_at}


@router.post("/me/notifications/read-all")
def mark_all_notifications_read(
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    updated = db.query(Notification).filter(
        Notification.user_id == user.id,
        Notification.read_at.is_(None),
    ).update({Notification.read_at: utcnow()}, synchronize_session=False)
    db.commit()
    return {"updated": updated}


@router.get("/me/settings/sessions")
def active_sessions(
    response: Response,
    session: UserSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        ).order_by(UserSession.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": str(item.id),
                "created_at": item.created_at,
                "expires_at": item.expires_at,
                "current": item.id == session.id,
            }
            for item in sessions
        ]
    }


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    data = await file.read(settings.avatar_max_bytes + 1)
    if len(data) > settings.avatar_max_bytes:
        raise HTTPException(status_code=413, detail="Avatar is too large.")
    if not data:
        raise HTTPException(status_code=422, detail="Avatar file is empty.")
    try:
        with Image.open(BytesIO(data)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=422, detail="Avatar must be a valid PNG or JPEG image.")
    try:
        with Image.open(BytesIO(data)) as image:
            image_format = image.format
            width, height = image.size
            if image_format not in {"PNG", "JPEG"}:
                raise HTTPException(status_code=422, detail="Avatar must be a PNG or JPEG image.")
            if width > 4096 or height > 4096:
                raise HTTPException(status_code=422, detail="Avatar dimensions are too large.")
            image = image.convert("RGB" if image_format == "JPEG" else "RGBA")
            storage = Path(settings.avatar_storage_dir)
            storage.mkdir(parents=True, exist_ok=True)
            filename = f"{secrets.token_hex(32)}.{ 'jpg' if image_format == 'JPEG' else 'png'}"
            target = storage / filename
            if image_format == "JPEG":
                image.save(target, "JPEG", quality=85, optimize=True)
            else:
                image.save(target, "PNG", optimize=True)
    except HTTPException:
        raise
    except (OSError, ValueError):
        raise HTTPException(status_code=422, detail="Avatar could not be processed.")

    profile = db.scalar(
        select(UserProfile)
        .where(UserProfile.user_id == user.id)
        .with_for_update()
    )
    if profile is None:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=404, detail="Profile not found.")
    previous_url = profile.profile_picture_url
    profile.profile_picture_url = f"/api/v1/users/me/avatar/{filename}"
    db.add(UserActivity(
        user_id=user.id,
        event_type="profile.avatar_updated",
        description="Updated profile avatar",
        metadata_json=None,
    ))
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Avatar could not be saved.")
    db.refresh(profile)
    if (
        previous_url
        and previous_url.startswith("/api/v1/users/me/avatar/")
        and profile.profile_picture_url != previous_url
    ):
        previous_filename = previous_url.rsplit("/", 1)[-1]
        if previous_filename != filename:
            previous_target = Path(settings.avatar_storage_dir) / previous_filename
            if previous_target.is_file() and previous_target.name == previous_filename:
                previous_target.unlink(missing_ok=True)
    return {"profile_picture_url": profile.profile_picture_url}


@router.get("/me/avatar/{filename}")
def get_avatar(filename: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> FileResponse:
    if Path(filename).name != filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=404, detail="Avatar not found.")
    profile = db.get(UserProfile, user.id)
    if profile is None or profile.profile_picture_url != f"/api/v1/users/me/avatar/{filename}":
        raise HTTPException(status_code=404, detail="Avatar not found.")
    target = Path(get_settings().avatar_storage_dir) / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Avatar not found.")
    media_type = "image/jpeg" if filename.lower().endswith(".jpg") else "image/png"
    return FileResponse(target, media_type=media_type)


@router.delete("/me/settings/sessions/{session_id}")
def revoke_session(
    session_id: str,
    response: Response,
    session: UserSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    target_id = _uuid(session_id)
    target = db.scalar(
        select(UserSession)
        .where(
            UserSession.id == target_id,
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    target.revoked_at = utcnow()
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="auth.session_revoked",
            target_id=str(target.id),
        )
    )
    db.commit()
    if target.id == session.id:
        settings = get_settings()
        response.delete_cookie(
            SESSION_COOKIE,
            path="/",
            secure=settings.cookie_secure,
            httponly=True,
            samesite="lax",
        )
        response.delete_cookie(
            CSRF_COOKIE,
            path="/",
            secure=settings.cookie_secure,
            httponly=True,
            samesite="lax",
        )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/me/settings/sessions/revoke-others")
def revoke_other_sessions(
    session: UserSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    now = utcnow()
    result = db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.id != session.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .values(revoked_at=now)
    )
    revoked_count = max(result.rowcount or 0, 0)
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="auth.other_sessions_revoked",
            target_id="other_sessions",
        )
    )
    db.commit()
    return {"revoked_count": revoked_count}
