import hashlib
import hmac
import json
import secrets
import unicodedata
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.dependencies import has_platform_permission
from app.models import (
    AuditLog,
    Lab,
    LabAttempt,
    LabCategory,
    LabCheckpoint,
    LabCompletion,
    LabPrerequisite,
    LabSubmission,
    LabVersion,
    Role,
    User,
    UserActivity,
    UserRole,
    utcnow,
)
from app.modules.practice_labs.schemas import LabCategoryInput, LabCreateInput, LabVersionInput


def _is_admin(db: Session, user_id: uuid.UUID) -> bool:
    return has_platform_permission(db, user_id, "platform.admin")


def _can_author(db: Session, user_id: uuid.UUID) -> bool:
    return _is_admin(db, user_id) or has_platform_permission(db, user_id, "labs.author")


def _require_author(db: Session, user: User) -> None:
    if not _can_author(db, user.id):
        raise HTTPException(status_code=403, detail="Practice Lab author permission required.")


def _require_admin(db: Session, user: User) -> None:
    if not _is_admin(db, user.id):
        raise HTTPException(status_code=403, detail="Platform administrator permission required.")


def _require_publisher(db: Session, user: User) -> None:
    if not has_platform_permission(db, user.id, "labs.publish"):
        raise HTTPException(status_code=403, detail="Practice Lab publish permission required.")


def capabilities(db: Session, user: User) -> dict:
    is_admin = _is_admin(db, user.id)
    can_author = has_platform_permission(db, user.id, "labs.author")
    return {
        "can_author": can_author,
        "can_publish": has_platform_permission(db, user.id, "labs.publish"),
        "can_manage_categories": is_admin,
    }


def _answer_key() -> bytes:
    key = get_settings().lab_answer_hmac_key
    if len(key.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=503,
            detail="Practice Lab answer verification is not configured.",
        )
    return key.encode("utf-8")


def _normalize_answer(answer: str) -> str:
    normalized = unicodedata.normalize("NFKC", answer).strip()
    if not normalized:
        raise HTTPException(status_code=422, detail="Answer cannot be blank.")
    return normalized


def _answer_digest(
    checkpoint_id: uuid.UUID,
    salt: str,
    answer: str,
    *,
    purpose: str,
) -> str:
    message = (
        f"techgaule:practice-labs:v1:{purpose}:{checkpoint_id}:{salt}:"
        f"{_normalize_answer(answer)}"
    ).encode("utf-8")
    return hmac.new(_answer_key(), message, hashlib.sha256).hexdigest()


def _set_checkpoint_answer(checkpoint: LabCheckpoint, answer: str) -> None:
    checkpoint.answer_salt = secrets.token_hex(16)
    checkpoint.answer_digest = _answer_digest(
        checkpoint.id,
        checkpoint.answer_salt,
        answer,
        purpose="checkpoint",
    )


def _record_activity(
    db: Session,
    user_id: uuid.UUID,
    event_type: str,
    description: str,
    metadata: dict,
) -> None:
    db.add(
        UserActivity(
            user_id=user_id,
            event_type=event_type,
            description=description[:500],
            metadata_json=json.dumps(metadata, separators=(",", ":"), sort_keys=True),
        )
    )


def _record_audit(
    db: Session,
    actor_id: uuid.UUID,
    event_type: str,
    target_id: uuid.UUID,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            event_type=event_type,
            target_id=str(target_id),
        )
    )


def _category_by_slug(db: Session, slug: str, *, active_only: bool = True) -> LabCategory:
    query = select(LabCategory).where(LabCategory.slug == slug)
    if active_only:
        query = query.where(LabCategory.is_active.is_(True))
    category = db.scalar(query)
    if category is None:
        raise HTTPException(status_code=422, detail="Lab category is not available.")
    return category


def _latest_published(db: Session, lab_id: uuid.UUID) -> LabVersion | None:
    return db.scalar(
        select(LabVersion)
        .where(LabVersion.lab_id == lab_id, LabVersion.status == "published")
        .order_by(LabVersion.version_number.desc())
        .limit(1)
    )


def _published_for_slug(db: Session, slug: str) -> tuple[Lab, LabVersion, LabCategory]:
    result = db.execute(
        select(Lab, LabVersion, LabCategory)
        .join(LabVersion, LabVersion.lab_id == Lab.id)
        .join(LabCategory, LabCategory.id == LabVersion.category_id)
        .where(
            Lab.slug == slug,
            LabVersion.status == "published",
            LabCategory.is_active.is_(True),
        )
        .order_by(LabVersion.version_number.desc())
        .limit(1)
    ).first()
    if result is None:
        raise HTTPException(status_code=404, detail="Practice Lab not found.")
    return result


def _completed_lab_ids(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(LabVersion.lab_id)
            .join(LabCompletion, LabCompletion.version_id == LabVersion.id)
            .where(LabCompletion.user_id == user_id)
            .distinct()
        ).all()
    )


def _checkpoint_progress(db: Session, attempt_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(LabSubmission.checkpoint_id)
            .where(LabSubmission.attempt_id == attempt_id, LabSubmission.is_correct.is_(True))
            .distinct()
        ).all()
    )


def _checkpoint_items(
    db: Session,
    version_id: uuid.UUID,
    *,
    solved_ids: set[uuid.UUID] | None = None,
    include_author_fields: bool = False,
) -> list[dict]:
    items = db.scalars(
        select(LabCheckpoint)
        .where(LabCheckpoint.version_id == version_id)
        .order_by(LabCheckpoint.position)
    ).all()
    return [
        {
            "id": str(item.id),
            "position": item.position,
            "title": item.title,
            "prompt": item.prompt,
            "is_required": item.is_required,
            "solved": item.id in solved_ids if solved_ids is not None else False,
            **({"has_answer": True} if include_author_fields else {}),
        }
        for item in items
    ]


def _version_fields(version: LabVersion) -> dict:
    return {
        "id": str(version.id),
        "version_number": version.version_number,
        "title": version.title,
        "summary": version.summary,
        "description_markdown": version.description_markdown,
        "learning_objectives": version.learning_objectives,
        "required_knowledge": version.required_knowledge,
        "instructions_markdown": version.instructions_markdown,
        "difficulty": version.difficulty,
        "estimated_minutes": version.estimated_minutes,
        "status": version.status,
        "published_at": version.published_at,
    }


def list_categories(db: Session) -> dict:
    categories = db.scalars(
        select(LabCategory)
        .where(LabCategory.is_active.is_(True))
        .order_by(LabCategory.name)
    ).all()
    return {"items": [_category_payload(category) for category in categories]}


def _category_payload(category: LabCategory) -> dict:
    return {
        "id": str(category.id),
        "slug": category.slug,
        "name": category.name,
        "description": category.description,
        "is_active": category.is_active,
    }


def list_labs(
    db: Session,
    user_id: uuid.UUID,
    *,
    search: str | None,
    category: str | None,
    difficulty: str | None,
    solved: str | None,
) -> dict:
    query = (
        select(Lab, LabVersion, LabCategory)
        .join(LabVersion, LabVersion.lab_id == Lab.id)
        .join(LabCategory, LabCategory.id == LabVersion.category_id)
        .where(LabVersion.status == "published", LabCategory.is_active.is_(True))
    )
    if category:
        query = query.where(LabCategory.slug == category)
    if difficulty:
        query = query.where(LabVersion.difficulty == difficulty)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.where(
            or_(
                LabVersion.title.ilike(pattern, escape="\\"),
                LabVersion.summary.ilike(pattern, escape="\\"),
                LabVersion.description_markdown.ilike(pattern, escape="\\"),
            )
        )
    rows = db.execute(query.order_by(LabVersion.title).limit(200)).all()
    completed = _completed_lab_ids(db, user_id)
    current_version_ids = [version.id for _, version, _ in rows]
    open_attempts = (
        db.scalars(
            select(LabAttempt.version_id).where(
                LabAttempt.user_id == user_id,
                LabAttempt.status == "in_progress",
                LabAttempt.version_id.in_(current_version_ids),
            )
        ).all()
        if current_version_ids
        else []
    )
    open_versions = set(open_attempts)
    items = []
    for lab, version, category_item in rows:
        is_completed = lab.id in completed
        if solved == "solved" and not is_completed:
            continue
        if solved == "unsolved" and is_completed:
            continue
        items.append(
            {
                "id": str(lab.id),
                "slug": lab.slug,
                **_version_fields(version),
                "category": _category_payload(category_item),
                "is_completed": is_completed,
                "has_in_progress_attempt": version.id in open_versions,
            }
        )
    return {"items": items}


def get_lab_detail(db: Session, user_id: uuid.UUID, slug: str) -> dict:
    lab, version, category = _published_for_slug(db, slug)
    prerequisite_rows = db.execute(
        select(Lab, LabVersion)
        .join(LabPrerequisite, LabPrerequisite.prerequisite_lab_id == Lab.id)
        .join(
            LabVersion,
            (LabVersion.lab_id == Lab.id) & (LabVersion.status == "published"),
        )
        .where(LabPrerequisite.version_id == version.id)
        .order_by(LabVersion.version_number.desc())
    ).all()
    latest_prerequisites: dict[uuid.UUID, tuple[Lab, LabVersion]] = {}
    for prerequisite_lab, prerequisite_version in prerequisite_rows:
        latest_prerequisites.setdefault(prerequisite_lab.id, (prerequisite_lab, prerequisite_version))
    completed_ids = _completed_lab_ids(db, user_id)
    prerequisites = [
        {
            "slug": prerequisite_lab.slug,
            "title": prerequisite_version.title,
            "is_completed": prerequisite_lab.id in completed_ids,
        }
        for prerequisite_lab, prerequisite_version in latest_prerequisites.values()
    ]
    return {
        "id": str(lab.id),
        "slug": lab.slug,
        **_version_fields(version),
        "category": _category_payload(category),
        "is_completed": lab.id in completed_ids,
        "can_start": all(item["is_completed"] for item in prerequisites),
        "prerequisites": prerequisites,
        "checkpoints": _checkpoint_items(db, version.id),
    }


def start_attempt(db: Session, user_id: uuid.UUID, slug: str) -> dict:
    lab, version, _ = _published_for_slug(db, slug)
    prerequisite_ids = db.scalars(
        select(LabPrerequisite.prerequisite_lab_id).where(
            LabPrerequisite.version_id == version.id
        )
    ).all()
    completed = _completed_lab_ids(db, user_id)
    if any(prerequisite_id not in completed for prerequisite_id in prerequisite_ids):
        raise HTTPException(status_code=409, detail="Complete the lab prerequisites before starting.")

    existing = db.scalar(
        select(LabAttempt).where(
            LabAttempt.user_id == user_id,
            LabAttempt.version_id == version.id,
            LabAttempt.status == "in_progress",
        )
    )
    if existing is not None:
        return {"attempt_id": str(existing.id), "status": existing.status, "created": False}

    attempt = LabAttempt(user_id=user_id, version_id=version.id)
    db.add(attempt)
    _record_activity(
        db,
        user_id,
        "practice_lab.started",
        f"Started {version.title}",
        {"lab_id": str(lab.id), "version_id": str(version.id)},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(LabAttempt).where(
                LabAttempt.user_id == user_id,
                LabAttempt.version_id == version.id,
                LabAttempt.status == "in_progress",
            )
        )
        if existing is None:
            raise
        return {"attempt_id": str(existing.id), "status": existing.status, "created": False}
    db.refresh(attempt)
    return {"attempt_id": str(attempt.id), "status": attempt.status, "created": True}


def _owned_attempt(
    db: Session,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    *,
    lock: bool = False,
) -> LabAttempt:
    query = select(LabAttempt).where(
        LabAttempt.id == attempt_id,
        LabAttempt.user_id == user_id,
    )
    if lock:
        query = query.with_for_update()
    attempt = db.scalar(query)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Lab attempt not found.")
    return attempt


def get_attempt(db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID) -> dict:
    attempt = _owned_attempt(db, user_id, attempt_id)
    version = db.get(LabVersion, attempt.version_id)
    lab = db.get(Lab, version.lab_id)
    category = db.get(LabCategory, version.category_id)
    solved = _checkpoint_progress(db, attempt.id)
    all_checkpoints = _checkpoint_items(db, version.id, solved_ids=solved)
    return {
        "attempt_id": str(attempt.id),
        "status": attempt.status,
        "started_at": attempt.started_at,
        "completed_at": attempt.completed_at,
        "lab": {
            "id": str(lab.id),
            "slug": lab.slug,
            **_version_fields(version),
            "category": _category_payload(category),
            "checkpoints": all_checkpoints,
        },
        "progress": {
            "completed_checkpoints": len(solved),
            "total_checkpoints": len(all_checkpoints),
            "required_checkpoints": sum(1 for checkpoint in all_checkpoints if checkpoint["is_required"]),
            "completed_required_checkpoints": sum(
                1
                for checkpoint in all_checkpoints
                if checkpoint["is_required"] and checkpoint["solved"]
            ),
        },
    }


def submit_checkpoint(
    db: Session,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    checkpoint_id: uuid.UUID,
    answer: str,
) -> dict:
    attempt = _owned_attempt(db, user_id, attempt_id, lock=True)
    if attempt.status != "in_progress":
        raise HTTPException(status_code=409, detail="This lab attempt is no longer active.")
    checkpoint = db.scalar(
        select(LabCheckpoint).where(
            LabCheckpoint.id == checkpoint_id,
            LabCheckpoint.version_id == attempt.version_id,
        )
    )
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Lab checkpoint not found.")

    solved_ids = _checkpoint_progress(db, attempt.id)
    if checkpoint.id in solved_ids:
        return _submission_result(db, attempt, checkpoint.id, True)

    submitted_answer_digest = _answer_digest(
        checkpoint.id,
        checkpoint.answer_salt,
        answer,
        purpose="submission",
    )
    candidate_digest = _answer_digest(
        checkpoint.id,
        checkpoint.answer_salt,
        answer,
        purpose="checkpoint",
    )
    correct = hmac.compare_digest(candidate_digest, checkpoint.answer_digest)
    db.add(
        LabSubmission(
            attempt_id=attempt.id,
            checkpoint_id=checkpoint.id,
            answer_digest=submitted_answer_digest,
            is_correct=correct,
        )
    )
    db.flush()
    if correct:
        solved_ids.add(checkpoint.id)
    required_ids = set(
        db.scalars(
            select(LabCheckpoint.id).where(
                LabCheckpoint.version_id == attempt.version_id,
                LabCheckpoint.is_required.is_(True),
            )
        ).all()
    )
    completed = bool(required_ids) and required_ids.issubset(solved_ids)
    if completed:
        attempt.status = "completed"
        attempt.completed_at = utcnow()
        db.add(
            LabCompletion(
                user_id=user_id,
                version_id=attempt.version_id,
                attempt_id=attempt.id,
                completed_at=attempt.completed_at,
            )
        )
        version = db.get(LabVersion, attempt.version_id)
        _record_activity(
            db,
            user_id,
            "practice_lab.completed",
            f"Completed {version.title}",
            {
                "lab_id": str(version.lab_id),
                "version_id": str(version.id),
                "attempt_id": str(attempt.id),
            },
        )
    db.commit()
    return _submission_result(db, attempt, checkpoint.id, correct)


def _submission_result(
    db: Session,
    attempt: LabAttempt,
    checkpoint_id: uuid.UUID,
    correct: bool,
) -> dict:
    checkpoints = db.scalars(
        select(LabCheckpoint).where(LabCheckpoint.version_id == attempt.version_id)
    ).all()
    solved_ids = _checkpoint_progress(db, attempt.id)
    return {
        "correct": correct,
        "message": "Checkpoint complete." if correct else "Not quite. Review the instructions and try again.",
        "checkpoint_id": str(checkpoint_id),
        "completed_checkpoints": len(solved_ids),
        "total_checkpoints": len(checkpoints),
        "completed_required_checkpoints": sum(
            1 for checkpoint in checkpoints if checkpoint.is_required and checkpoint.id in solved_ids
        ),
        "required_checkpoints": sum(1 for checkpoint in checkpoints if checkpoint.is_required),
        "completed": attempt.status == "completed",
    }


def my_progress(db: Session, user_id: uuid.UUID) -> dict:
    attempts = db.execute(
        select(LabAttempt, LabVersion, Lab)
        .join(LabVersion, LabVersion.id == LabAttempt.version_id)
        .join(Lab, Lab.id == LabVersion.lab_id)
        .where(LabAttempt.user_id == user_id, LabAttempt.status == "in_progress")
        .order_by(LabAttempt.started_at.desc())
    ).all()
    completions = db.execute(
        select(LabCompletion, LabVersion, Lab)
        .join(LabVersion, LabVersion.id == LabCompletion.version_id)
        .join(Lab, Lab.id == LabVersion.lab_id)
        .where(LabCompletion.user_id == user_id)
        .order_by(LabCompletion.completed_at.desc())
    ).all()
    in_progress_items = [
        {
            "attempt_id": str(attempt.id),
            "slug": lab.slug,
            "title": version.title,
            "version_number": version.version_number,
            "started_at": attempt.started_at,
            "completed_checkpoints": len(_checkpoint_progress(db, attempt.id)),
            "total_checkpoints": db.scalar(
                select(func.count(LabCheckpoint.id)).where(
                    LabCheckpoint.version_id == version.id
                )
            )
            or 0,
        }
        for attempt, version, lab in attempts
    ]
    completed_items = [
        {
            "slug": lab.slug,
            "title": version.title,
            "version_number": version.version_number,
            "completed_at": completion.completed_at,
        }
        for completion, version, lab in completions
    ]
    distinct_completed = {item["slug"] for item in completed_items}
    return {
        "summary": {
            "started": len(in_progress_items),
            "completed": len(distinct_completed),
            "in_progress": len(in_progress_items),
        },
        "in_progress": in_progress_items,
        "completed": completed_items,
    }


def _admin_lab(db: Session, user: User, lab_id: uuid.UUID) -> Lab:
    _require_author(db, user)
    lab = db.get(Lab, lab_id)
    if lab is None or (not _is_admin(db, user.id) and lab.author_id != user.id):
        raise HTTPException(status_code=404, detail="Practice Lab not found.")
    return lab


def _version_author_payload(db: Session, version: LabVersion) -> dict:
    prerequisites = db.scalars(
        select(LabPrerequisite.prerequisite_lab_id).where(
            LabPrerequisite.version_id == version.id
        )
    ).all()
    return {
        **_version_fields(version),
        "category_slug": db.get(LabCategory, version.category_id).slug,
        "prerequisites": [str(item) for item in prerequisites],
        "checkpoints": _checkpoint_items(
            db,
            version.id,
            include_author_fields=True,
        ),
    }


def admin_labs(db: Session, user: User) -> dict:
    _require_author(db, user)
    query = select(Lab).order_by(Lab.updated_at.desc())
    if not _is_admin(db, user.id):
        query = query.where(Lab.author_id == user.id)
    labs = db.scalars(query).all()
    items = []
    for lab in labs:
        versions = db.scalars(
            select(LabVersion)
            .where(LabVersion.lab_id == lab.id)
            .order_by(LabVersion.version_number.desc())
        ).all()
        items.append(
            {
                "id": str(lab.id),
                "slug": lab.slug,
                "author_id": str(lab.author_id),
                "versions": [_version_author_payload(db, version) for version in versions],
            }
        )
    return {"items": items}


def admin_categories(db: Session, user: User) -> dict:
    _require_admin(db, user)
    categories = db.scalars(select(LabCategory).order_by(LabCategory.name)).all()
    return {"items": [_category_payload(category) for category in categories]}


def list_lab_authors(db: Session, user: User) -> dict:
    _require_admin(db, user)
    authors = db.scalars(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.scope == "platform", Role.name == "lab_author")
        .order_by(User.username)
    ).all()
    return {
        "items": [
            {"id": str(author.id), "username": author.username, "status": author.status}
            for author in authors
        ]
    }


def grant_lab_author(db: Session, admin: User, username: str) -> dict:
    _require_admin(db, admin)
    author = db.scalar(select(User).where(func.lower(User.username) == username.lower()))
    if author is None or author.status != "active":
        raise HTTPException(status_code=404, detail="Active user not found.")
    role = db.scalar(
        select(Role).where(Role.scope == "platform", Role.name == "lab_author")
    )
    if role is None:
        raise HTTPException(status_code=503, detail="Practice Lab author role is not initialized.")
    existing = db.scalar(
        select(UserRole).where(UserRole.user_id == author.id, UserRole.role_id == role.id)
    )
    if existing is None:
        db.add(UserRole(user_id=author.id, role_id=role.id, granted_by_id=admin.id))
        _record_audit(db, admin.id, "labs.author.granted", author.id)
        db.commit()
    return {"id": str(author.id), "username": author.username, "status": author.status}


def revoke_lab_author(db: Session, admin: User, user_id: uuid.UUID) -> dict:
    _require_admin(db, admin)
    role = db.scalar(
        select(Role).where(Role.scope == "platform", Role.name == "lab_author")
    )
    author = db.get(User, user_id)
    if role is None or author is None:
        raise HTTPException(status_code=404, detail="Practice Lab author not found.")
    assignment = db.scalar(
        select(UserRole).where(UserRole.user_id == author.id, UserRole.role_id == role.id)
    )
    if assignment is not None:
        db.delete(assignment)
        _record_audit(db, admin.id, "labs.author.revoked", author.id)
        db.commit()
    return {"id": str(author.id), "username": author.username, "status": author.status}


def _create_category(db: Session, payload: LabCategoryInput) -> LabCategory:
    category = LabCategory(
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A category with this slug already exists.") from None
    db.refresh(category)
    return category


def create_category(db: Session, user: User, payload: LabCategoryInput) -> dict:
    _require_admin(db, user)
    return _category_payload(_create_category(db, payload))


def update_category(
    db: Session,
    user: User,
    category_id: uuid.UUID,
    payload: LabCategoryInput,
) -> dict:
    _require_admin(db, user)
    category = db.get(LabCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Lab category not found.")
    category.slug = payload.slug
    category.name = payload.name
    category.description = payload.description
    category.is_active = payload.is_active
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A category with this slug already exists.") from None
    db.refresh(category)
    return _category_payload(category)


def _new_version(
    db: Session,
    lab: Lab,
    user_id: uuid.UUID,
    version_number: int,
    payload: LabVersionInput,
) -> LabVersion:
    category = _category_by_slug(db, payload.category_slug)
    version = LabVersion(
        lab_id=lab.id,
        category_id=category.id,
        version_number=version_number,
        title=payload.title,
        summary=payload.summary,
        description_markdown=payload.description_markdown,
        learning_objectives=payload.learning_objectives,
        required_knowledge=payload.required_knowledge,
        instructions_markdown=payload.instructions_markdown,
        difficulty=payload.difficulty,
        estimated_minutes=payload.estimated_minutes,
        created_by_id=user_id,
    )
    db.add(version)
    db.flush()
    _save_checkpoints(db, version, payload)
    _save_prerequisites(db, version, payload.prerequisites, lab.id)
    return version


def _save_checkpoints(db: Session, version: LabVersion, payload: LabVersionInput) -> None:
    checkpoint_ids = [item.id for item in payload.checkpoints if item.id is not None]
    if len(set(checkpoint_ids)) != len(checkpoint_ids):
        raise HTTPException(status_code=422, detail="Checkpoints must be unique.")
    existing = {
        checkpoint.id: checkpoint
        for checkpoint in db.scalars(
            select(LabCheckpoint).where(LabCheckpoint.version_id == version.id)
        ).all()
    }
    retained: set[uuid.UUID] = set()
    for position, item in enumerate(payload.checkpoints, start=1):
        checkpoint = existing.get(item.id) if item.id else None
        if item.id and checkpoint is None:
            raise HTTPException(status_code=422, detail="Checkpoint does not belong to this draft.")
        if checkpoint is None:
            if item.answer is None:
                raise HTTPException(status_code=422, detail="A correct answer is required for new checkpoints.")
            checkpoint = LabCheckpoint(
                id=uuid.uuid4(),
                version_id=version.id,
                position=position,
                title=item.title,
                prompt=item.prompt,
                is_required=item.is_required,
                answer_salt="",
                answer_digest="",
            )
            _set_checkpoint_answer(checkpoint, item.answer)
            db.add(checkpoint)
        else:
            retained.add(checkpoint.id)
            checkpoint.position = position
            checkpoint.title = item.title
            checkpoint.prompt = item.prompt
            checkpoint.is_required = item.is_required
            if item.answer is not None:
                _set_checkpoint_answer(checkpoint, item.answer)
        retained.add(checkpoint.id)
    for checkpoint_id, checkpoint in existing.items():
        if checkpoint_id not in retained:
            db.delete(checkpoint)
    db.flush()


def _save_prerequisites(
    db: Session,
    version: LabVersion,
    prerequisite_ids: list[uuid.UUID],
    lab_id: uuid.UUID,
) -> None:
    if len(set(prerequisite_ids)) != len(prerequisite_ids):
        raise HTTPException(status_code=422, detail="Prerequisites must be unique.")
    if lab_id in prerequisite_ids:
        raise HTTPException(status_code=422, detail="A lab cannot require itself.")
    existing_labs = set(
        db.scalars(select(Lab.id).where(Lab.id.in_(prerequisite_ids))).all()
    ) if prerequisite_ids else set()
    if existing_labs != set(prerequisite_ids):
        raise HTTPException(status_code=422, detail="One or more prerequisite labs do not exist.")
    db.execute(
        LabPrerequisite.__table__.delete().where(LabPrerequisite.version_id == version.id)
    )
    db.add_all(
        LabPrerequisite(version_id=version.id, prerequisite_lab_id=prerequisite_id)
        for prerequisite_id in prerequisite_ids
    )


def create_lab(db: Session, user: User, payload: LabCreateInput) -> dict:
    _require_author(db, user)
    _category_by_slug(db, payload.category_slug)
    lab = Lab(slug=payload.slug, author_id=user.id)
    db.add(lab)
    try:
        db.flush()
        version = _new_version(db, lab, user.id, 1, payload)
        _record_activity(
            db,
            user.id,
            "practice_lab.draft_created",
            f"Created Practice Lab draft: {payload.title}",
            {"lab_id": str(lab.id), "version_id": str(version.id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A lab with this slug already exists.") from None
    return {"id": str(lab.id), "slug": lab.slug, "version": _version_author_payload(db, version)}


def create_lab_version(
    db: Session,
    user: User,
    lab_id: uuid.UUID,
    payload: LabVersionInput,
) -> dict:
    lab = _admin_lab(db, user, lab_id)
    draft = db.scalar(
        select(LabVersion).where(LabVersion.lab_id == lab.id, LabVersion.status == "draft")
    )
    if draft is not None:
        raise HTTPException(status_code=409, detail="This lab already has a draft version.")
    latest_number = db.scalar(
        select(func.max(LabVersion.version_number)).where(LabVersion.lab_id == lab.id)
    ) or 0
    try:
        version = _new_version(db, lab, user.id, latest_number + 1, payload)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A draft version already exists.") from None
    return {"id": str(lab.id), "slug": lab.slug, "version": _version_author_payload(db, version)}


def update_lab_version(
    db: Session,
    user: User,
    version_id: uuid.UUID,
    payload: LabVersionInput,
) -> dict:
    version = db.get(LabVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Practice Lab draft not found.")
    lab = _admin_lab(db, user, version.lab_id)
    if version.status != "draft":
        raise HTTPException(status_code=409, detail="Published lab versions cannot be edited.")
    category = _category_by_slug(db, payload.category_slug)
    version.category_id = category.id
    version.title = payload.title
    version.summary = payload.summary
    version.description_markdown = payload.description_markdown
    version.learning_objectives = payload.learning_objectives
    version.required_knowledge = payload.required_knowledge
    version.instructions_markdown = payload.instructions_markdown
    version.difficulty = payload.difficulty
    version.estimated_minutes = payload.estimated_minutes
    try:
        _save_checkpoints(db, version, payload)
        _save_prerequisites(db, version, payload.prerequisites, lab.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The draft could not be saved.") from None
    return _version_author_payload(db, version)


def _published_prerequisite_ids(db: Session, version_id: uuid.UUID) -> list[uuid.UUID]:
    return db.scalars(
        select(LabPrerequisite.prerequisite_lab_id).where(
            LabPrerequisite.version_id == version_id
        )
    ).all()


def _check_prerequisite_graph(
    db: Session,
    lab_id: uuid.UUID,
    prerequisite_ids: list[uuid.UUID],
) -> None:
    pending = list(prerequisite_ids)
    visited: set[uuid.UUID] = set()
    while pending:
        current_id = pending.pop()
        if current_id == lab_id:
            raise HTTPException(status_code=422, detail="Lab prerequisites cannot contain a cycle.")
        if current_id in visited:
            continue
        visited.add(current_id)
        published = _latest_published(db, current_id)
        if published is not None:
            pending.extend(_published_prerequisite_ids(db, published.id))


def publish_lab_version(db: Session, user: User, version_id: uuid.UUID) -> dict:
    _require_publisher(db, user)
    version = db.get(LabVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Practice Lab draft not found.")
    if version.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft versions can be published.")
    checkpoints = db.scalars(
        select(LabCheckpoint).where(LabCheckpoint.version_id == version.id)
    ).all()
    if not checkpoints or not any(checkpoint.is_required for checkpoint in checkpoints):
        raise HTTPException(
            status_code=422,
            detail="A published lab needs at least one required checkpoint.",
        )
    category = db.get(LabCategory, version.category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=422, detail="Choose an active category before publishing.")
    prerequisites = _published_prerequisite_ids(db, version.id)
    if any(_latest_published(db, prerequisite_id) is None for prerequisite_id in prerequisites):
        raise HTTPException(status_code=422, detail="Every prerequisite must be published first.")
    _check_prerequisite_graph(db, version.lab_id, prerequisites)

    previous_versions = db.scalars(
        select(LabVersion).where(
            LabVersion.lab_id == version.lab_id,
            LabVersion.status == "published",
        )
    ).all()
    now = utcnow()
    for previous in previous_versions:
        previous.status = "retired"
    db.flush()
    version.status = "published"
    version.published_by_id = user.id
    version.published_at = now
    _record_activity(
        db,
        user.id,
        "practice_lab.published",
        f"Published {version.title} v{version.version_number}",
        {"lab_id": str(version.lab_id), "version_id": str(version.id)},
    )
    _record_audit(db, user.id, "labs.version.published", version.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This lab version was published concurrently.") from None
    return _version_author_payload(db, version)


def unpublish_lab_version(db: Session, user: User, version_id: uuid.UUID) -> dict:
    _require_publisher(db, user)
    version = db.get(LabVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Practice Lab version not found.")
    if version.status != "published":
        raise HTTPException(status_code=409, detail="Only a published version can be unpublished.")
    version.status = "retired"
    _record_activity(
        db,
        user.id,
        "practice_lab.unpublished",
        f"Unpublished {version.title} v{version.version_number}",
        {"lab_id": str(version.lab_id), "version_id": str(version.id)},
    )
    _record_audit(db, user.id, "labs.version.unpublished", version.id)
    db.commit()
    return _version_author_payload(db, version)
