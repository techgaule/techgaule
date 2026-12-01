from celery import Celery

from app.config import get_settings

settings = get_settings()
celery_app = Celery(
    "techgaule",
    broker=settings.redis_url,
    backend=settings.redis_url,
)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)
