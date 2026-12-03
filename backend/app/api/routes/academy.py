import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import require_csrf, require_platform_permission
from app.modules.academy.service import list_modules_for_authoring, update_module_content
from app.models import User

router = APIRouter(prefix="/academy", tags=["academy"])


@router.get("/admin/modules")
def authoring_modules(
    _: User = Depends(require_platform_permission("platform.admin")),
    db: Session = Depends(get_db),
) -> dict:
    return list_modules_for_authoring(db)


@router.put("/admin/modules/{module_id}/content")
def save_module_content(
    module_id: str,
    payload: dict,
    _: User = Depends(require_platform_permission("platform.admin")),
    __: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    content = payload.get("content_markdown")
    if set(payload) != {"content_markdown"} or not isinstance(content, str):
        raise HTTPException(status_code=422, detail="content_markdown is required.")
    if len(content) > 50_000:
        raise HTTPException(status_code=422, detail="Lesson content is too long.")
    try:
        parsed_id = uuid.UUID(module_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Learning module not found.") from None
    return update_module_content(db, parsed_id, content)
