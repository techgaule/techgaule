import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user, require_csrf
from app.models import User
from app.modules.practice_labs import service
from app.modules.practice_labs.schemas import (
    LabCategoryInput,
    LabCreateInput,
    LabAuthorGrantInput,
    LabSubmissionInput,
    LabVersionInput,
)


router = APIRouter(prefix="/labs", tags=["practice-labs"])


@router.get("/admin/capabilities")
def authoring_capabilities(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.capabilities(db, user)


@router.get("/categories")
def categories(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.list_categories(db)


@router.get("/admin/categories")
def admin_categories(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.admin_categories(db, user)


@router.get("/admin/authors")
def lab_authors(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.list_lab_authors(db, user)


@router.post("/admin/authors")
def grant_lab_author(
    payload: LabAuthorGrantInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.grant_lab_author(db, user, payload.username)


@router.delete("/admin/authors/{user_id}")
def revoke_lab_author(
    user_id: uuid.UUID,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.revoke_lab_author(db, user, user_id)


@router.post("/admin/categories", status_code=status.HTTP_201_CREATED)
def create_category(
    payload: LabCategoryInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.create_category(db, user, payload)


@router.put("/admin/categories/{category_id}")
def update_category(
    category_id: uuid.UUID,
    payload: LabCategoryInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.update_category(db, user, category_id, payload)


@router.get("/admin/labs")
def admin_labs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.admin_labs(db, user)


@router.post("/admin/labs", status_code=status.HTTP_201_CREATED)
def create_lab(
    payload: LabCreateInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.create_lab(db, user, payload)


@router.post("/admin/labs/{lab_id}/versions", status_code=status.HTTP_201_CREATED)
def create_lab_version(
    lab_id: uuid.UUID,
    payload: LabVersionInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.create_lab_version(db, user, lab_id, payload)


@router.put("/admin/versions/{version_id}")
def update_lab_version(
    version_id: uuid.UUID,
    payload: LabVersionInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.update_lab_version(db, user, version_id, payload)


@router.post("/admin/versions/{version_id}/publish")
def publish_lab_version(
    version_id: uuid.UUID,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.publish_lab_version(db, user, version_id)


@router.post("/admin/versions/{version_id}/unpublish")
def unpublish_lab_version(
    version_id: uuid.UUID,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.unpublish_lab_version(db, user, version_id)


@router.get("")
def list_labs(
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    difficulty: Literal["beginner", "easy", "medium", "hard"] | None = None,
    solved: Literal["solved", "unsolved"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.list_labs(
        db,
        user.id,
        search=search,
        category=category,
        difficulty=difficulty,
        solved=solved,
    )


@router.get("/my-progress")
def my_progress(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.my_progress(db, user.id)


@router.get("/attempts/{attempt_id}")
def get_attempt(
    attempt_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.get_attempt(db, user.id, attempt_id)


@router.post("/attempts/{attempt_id}/submissions")
def submit_checkpoint(
    attempt_id: uuid.UUID,
    payload: LabSubmissionInput,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.submit_checkpoint(
        db,
        user.id,
        attempt_id,
        payload.checkpoint_id,
        payload.answer,
    )


@router.get("/{slug}")
def get_lab(
    slug: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return service.get_lab_detail(db, user.id, slug)


@router.post("/{slug}/attempts")
def start_attempt(
    slug: str,
    user: User = Depends(get_current_user),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    return service.start_attempt(db, user.id, slug)
