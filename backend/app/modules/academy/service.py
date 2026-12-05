import json
import uuid

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    LearningEnrollment,
    LearningModule,
    LearningPath,
    LearningProgress,
    UserActivity,
    utcnow,
)


def learning_dashboard_counts(db: Session, user_id: uuid.UUID) -> tuple[int, int]:
    enrolled = db.scalar(
        select(func.count(LearningEnrollment.id)).where(
            LearningEnrollment.user_id == user_id
        )
    ) or 0
    completed = db.scalar(
        select(func.count(LearningProgress.id))
        .join(LearningEnrollment, LearningEnrollment.id == LearningProgress.enrollment_id)
        .where(
            LearningEnrollment.user_id == user_id,
            LearningProgress.completed.is_(True),
        )
    ) or 0
    return int(enrolled), int(completed)


def list_user_achievements(db: Session, user_id: uuid.UUID) -> dict:
    enrolled, completed = learning_dashboard_counts(db, user_id)
    completed_paths = db.scalar(
        select(func.count(LearningEnrollment.id)).where(
            LearningEnrollment.user_id == user_id,
            LearningEnrollment.completed_at.is_not(None),
        )
    ) or 0
    definitions = [
        ("first-lesson", "First Steps", "Complete your first learning module.", 1, completed),
        ("curious-mind", "Curious Mind", "Complete five learning modules.", 5, completed),
        ("pathfinder", "Pathfinder", "Finish a complete learning path.", 1, completed_paths),
        ("dedicated-learner", "Dedicated Learner", "Finish three learning paths.", 3, completed_paths),
    ]
    return {
        "items": [
            {
                "id": key,
                "title": title,
                "description": description,
                "earned": progress >= target,
                "progress": min(progress, target),
                "target": target,
            }
            for key, title, description, target, progress in definitions
        ],
        "learning_paths_enrolled": enrolled,
    }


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


def list_learning_paths(db: Session) -> dict:
    paths = db.scalars(
        select(LearningPath)
        .where(LearningPath.published.is_(True))
        .order_by(LearningPath.title)
    ).all()
    return {"items": [_learning_path_payload(path) for path in paths]}


def enroll_user(db: Session, user_id: uuid.UUID, path_id: uuid.UUID) -> dict:
    path = db.get(LearningPath, path_id)
    if path is None or not path.published:
        raise HTTPException(status_code=404, detail="Learning path not found.")
    existing = db.scalar(
        select(LearningEnrollment).where(
            LearningEnrollment.user_id == user_id,
            LearningEnrollment.learning_path_id == path.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="You are already enrolled in this learning path.",
        )

    enrollment = LearningEnrollment(user_id=user_id, learning_path_id=path.id)
    db.add(enrollment)
    db.flush()
    modules = db.scalars(
        select(LearningModule)
        .where(
            LearningModule.learning_path_id == path.id,
            LearningModule.published.is_(True),
        )
        .order_by(LearningModule.position)
    ).all()
    for module in modules:
        db.add(LearningProgress(enrollment_id=enrollment.id, module_id=module.id))
    db.add(
        UserActivity(
            user_id=user_id,
            event_type="learning.enrolled",
            description=f"Enrolled in {path.title}",
            metadata_json=json.dumps({"learning_path_id": str(path.id)}),
        )
    )
    db.commit()
    db.refresh(enrollment)
    return {"id": str(enrollment.id), "learning_path_id": str(path.id)}


def list_user_enrollments(db: Session, user_id: uuid.UUID) -> dict:
    enrollments = db.scalars(
        select(LearningEnrollment)
        .where(LearningEnrollment.user_id == user_id)
        .order_by(LearningEnrollment.updated_at.desc())
    ).all()
    items = []
    for enrollment in enrollments:
        path = db.get(LearningPath, enrollment.learning_path_id)
        module_progress = db.execute(
            select(LearningModule.slug, LearningProgress.completed)
            .join(LearningProgress, LearningProgress.module_id == LearningModule.id)
            .where(
                LearningModule.learning_path_id == path.id,
                LearningModule.published.is_(True),
                LearningProgress.enrollment_id == enrollment.id,
            )
            .order_by(LearningModule.position)
        ).all()
        completed = sum(1 for _, is_completed in module_progress if is_completed)
        total = len(module_progress)
        percent = round((completed / total) * 100) if total else 0
        items.append(
            {
                "id": str(enrollment.id),
                "path": _learning_path_payload(path),
                "progress_percent": percent,
                "completed_modules": completed,
                "total_modules": total,
                "completed": completed == total and total > 0,
                "next_module_slug": next(
                    (slug for slug, is_completed in module_progress if not is_completed),
                    None,
                ),
                "last_accessed_at": enrollment.last_accessed_at,
                "created_at": enrollment.created_at,
            }
        )
    return {"items": items}


def get_enrolled_learning_path(
    db: Session, user_id: uuid.UUID, path_id: uuid.UUID
) -> dict:
    path = db.get(LearningPath, path_id)
    enrollment = db.scalar(
        select(LearningEnrollment).where(
            LearningEnrollment.user_id == user_id,
            LearningEnrollment.learning_path_id == path_id,
        )
    )
    if path is None or not path.published or enrollment is None:
        raise HTTPException(status_code=404, detail="Learning path not found.")

    rows = db.execute(
        select(LearningModule, LearningProgress)
        .join(LearningProgress, LearningProgress.module_id == LearningModule.id)
        .where(
            LearningModule.learning_path_id == path.id,
            LearningModule.published.is_(True),
            LearningProgress.enrollment_id == enrollment.id,
        )
        .order_by(LearningModule.position)
    ).all()
    enrollment.last_accessed_at = utcnow()
    db.commit()
    return {
        "path": _learning_path_payload(path),
        "modules": [
            {
                "id": str(module.id),
                "slug": module.slug,
                "title": module.title,
                "position": module.position,
                "content_markdown": module.content_markdown,
                "progress_id": str(progress.id),
                "completed": progress.completed,
            }
            for module, progress in rows
        ],
    }


def list_modules_for_authoring(db: Session) -> dict:
    rows = db.execute(
        select(LearningModule, LearningPath)
        .join(LearningPath, LearningPath.id == LearningModule.learning_path_id)
        .order_by(LearningPath.title, LearningModule.position)
    ).all()
    return {
        "items": [
            {
                "id": str(module.id),
                "slug": module.slug,
                "title": module.title,
                "position": module.position,
                "published": module.published,
                "path_id": str(path.id),
                "path_title": path.title,
                "content_markdown": module.content_markdown,
            }
            for module, path in rows
        ]
    }


def update_module_content(db: Session, module_id: uuid.UUID, content_markdown: str) -> dict:
    module = db.get(LearningModule, module_id)
    if module is None:
        raise HTTPException(status_code=404, detail="Learning module not found.")
    module.content_markdown = content_markdown
    db.commit()
    return {"id": str(module.id), "content_markdown": module.content_markdown}


def update_user_progress(
    db: Session,
    progress_id: uuid.UUID,
    user_id: uuid.UUID,
    completed: bool,
) -> dict:
    progress = db.get(LearningProgress, progress_id)
    if progress is None:
        raise HTTPException(status_code=404, detail="Learning progress not found.")
    enrollment = db.get(LearningEnrollment, progress.enrollment_id)
    if enrollment is None or enrollment.user_id != user_id:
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
        raise HTTPException(
            status_code=409,
            detail="Completed modules cannot be marked incomplete.",
        )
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
            select(func.count(LearningProgress.id)).where(
                LearningProgress.enrollment_id == enrollment.id,
                LearningProgress.completed.is_(True),
            )
        ) or 0
        if total > 0 and completed_count == total:
            enrollment.completed_at = enrollment.completed_at or now
    db.add(
        UserActivity(
            user_id=user_id,
            event_type="learning.progress_updated",
            description="Updated learning module progress",
            metadata_json=json.dumps(
                {"module_id": str(progress.module_id), "completed": completed}
            ),
        )
    )
    db.commit()
    return {"id": str(progress.id), "completed": progress.completed}
