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

from app.dependencies import CSRF_COOKIE, SESSION_COOKIE, get_current_session
from app.db import get_db
from app.dependencies import get_current_user, has_platform_permission, require_csrf
from app.models import (
    AuditLog,
    Notification,
    User,
    UserSession,
    UserActivity,
    UserProfile,
    utcnow,
)
from app.config import get_settings
from app.modules.academy.service import (
    enroll_user,
    get_enrolled_learning_path,
    list_user_achievements,
    learning_dashboard_counts,
    list_learning_paths,
    list_user_enrollments,
    update_user_progress,
)
from app.modules.community.service import (
    user_community_summary,
    user_organization_count,
    user_organization_roles,
)
from app.modules.identity.presenters import user_response

router = APIRouter(prefix="/users", tags=["users"])


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Resource not found.")


@router.get("/me/dashboard")
def user_dashboard(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    roles = user_organization_roles(db, user.id)
    learning_paths_enrolled, completed_learning_modules = learning_dashboard_counts(
        db, user.id
    )
    return {
        "user": user_response(db, user),
        "organization_count": user_organization_count(db, user.id),
        "organization_roles": roles,
        "learning_paths_enrolled": learning_paths_enrolled,
        "completed_learning_modules": completed_learning_modules,
        "capabilities": {
            "can_access_challenge_studio": any(
                has_platform_permission(db, user.id, permission)
                for permission in (
                    "challenges.author",
                    "challenges.review",
                    "challenges.publish",
                )
            ),
            "can_access_academy_content": has_platform_permission(
                db, user.id, "platform.admin"
            ),
        },
        "challenge_status": "unavailable",
        "notice": "Challenge statistics will appear when CTFd integration is available.",
    }


@router.get("/me/community-summary")
def community_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return user_community_summary(db, user.id)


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
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_learning_paths(db)


@router.get("/me/learning-paths/{path_id}")
def learning_path_detail(
    path_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_enrolled_learning_path(db, user.id, _uuid(path_id))


@router.post("/me/learning-paths/{path_id}/enroll", status_code=status.HTTP_201_CREATED)
def enroll_learning_path(
    path_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return enroll_user(db, user.id, _uuid(path_id))


@router.get("/me/learning-enrollments")
def learning_enrollments(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_user_enrollments(db, user.id)


@router.get("/me/achievements")
def learning_achievements(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return list_user_achievements(db, user.id)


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
    return update_user_progress(db, _uuid(progress_id), user.id, completed)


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
