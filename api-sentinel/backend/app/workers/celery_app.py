"""Celery application: broker config and the beat schedule."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings
from app.core.logging import setup_logging

settings = get_settings()
setup_logging(settings.log_level)

celery_app = Celery("api_sentinel", broker=settings.redis_url, include=["app.workers.tasks"])

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_ignore_result=True,
    # Reliability: acknowledge after the task ran, fetch one task at a time per slot.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 600},
    beat_schedule={
        # Finds endpoints whose next_check_at has passed and queues one check task each.
        "dispatch-due-checks": {
            "task": "monitoring.dispatch_due_checks",
            "schedule": float(settings.dispatch_interval_seconds),
            "options": {"expires": float(settings.dispatch_interval_seconds)},
        },
        "purge-old-results": {
            "task": "monitoring.purge_old_results",
            "schedule": crontab(hour=3, minute=15),
        },
    },
)
