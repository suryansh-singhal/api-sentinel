"""Bridge between the API and Celery for on-demand checks."""

from __future__ import annotations


class CeleryCheckDispatcher:
    def dispatch(self, endpoint_id: int) -> None:
        from app.workers.tasks import run_check  # lazy import: Celery is only needed here

        run_check.delay(endpoint_id)
