"""Executes checks, records results and manages the incident lifecycle."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.enums import IncidentStatus, NotificationEvent
from app.models import CheckResult, Incident, MonitoredEndpoint
from app.repositories.endpoint_repository import EndpointRepository
from app.repositories.incident_repository import IncidentRepository
from app.repositories.result_repository import ResultRepository
from app.services.endpoint_mapper import to_check_target
from app.services.health_checker import CheckOutcome, HealthChecker
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

# Called with (incident_id, event) *after* the transaction commits.
IncidentNotifier = Callable[[int, str], None]


class MonitoringService:
    def __init__(
        self,
        db: Session,
        checker: HealthChecker,
        *,
        notify: IncidentNotifier | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.checker = checker
        self.notify = notify
        self.settings = settings or get_settings()
        self.endpoints = EndpointRepository(db)
        self.results = ResultRepository(db)
        self.incidents = IncidentRepository(db)

    def run_check(self, endpoint_id: int) -> CheckResult | None:
        """Run one check for ``endpoint_id`` and persist the outcome.

        Returns ``None`` if the endpoint vanished or is paused. The DB transaction
        is released while the (potentially slow) network request runs, so a pool
        connection is never held hostage by a slow target.
        """
        endpoint = self.endpoints.get(endpoint_id)
        if endpoint is None or endpoint.is_paused:
            self.db.rollback()
            return None
        target = to_check_target(endpoint)
        self.db.rollback()

        outcome = self.checker.check(target)
        return self.record_outcome(endpoint_id, outcome)

    def record_outcome(
        self, endpoint_id: int, outcome: CheckOutcome, *, checked_at: datetime | None = None
    ) -> CheckResult | None:
        now = checked_at or utcnow()
        endpoint = self.endpoints.get(endpoint_id, for_update=True)  # serialise per endpoint
        if endpoint is None or endpoint.is_paused:
            # Deleted or paused while the request was in flight: discard the outcome.
            self.db.rollback()
            return None

        result = self.results.add(
            CheckResult(
                endpoint_id=endpoint.id,
                checked_at=now,
                success=outcome.success,
                status_code=outcome.status_code,
                response_time_ms=outcome.response_time_ms,
                error_type=outcome.error_type,
                error_message=outcome.error_message,
            )
        )
        event = self._apply_outcome(endpoint, outcome, now)
        try:
            self.db.commit()
        except IntegrityError:
            # Only possible if two workers raced to open the same incident.
            self.db.rollback()
            logger.warning("Duplicate incident prevented for endpoint %s", endpoint_id)
            return None

        if event is not None and self.notify is not None:
            incident_id, event_name = event
            try:
                self.notify(incident_id, event_name)
            except Exception:  # alerting must never break monitoring
                logger.exception("Failed to queue %s notification for incident %s", event_name, incident_id)
        return result

    # ---------------------------------------------------------------- state machine
    def _apply_outcome(
        self, endpoint: MonitoredEndpoint, outcome: CheckOutcome, now: datetime
    ) -> tuple[int, str] | None:
        endpoint.last_checked_at = now
        endpoint.last_status_code = outcome.status_code
        endpoint.last_response_time_ms = outcome.response_time_ms
        open_incident = self.incidents.get_open_for_endpoint(endpoint.id)

        if outcome.success:
            endpoint.current_status = "up"
            endpoint.consecutive_failures = 0
            endpoint.failing_since = None
            if open_incident is not None:
                open_incident.status = IncidentStatus.RESOLVED.value
                open_incident.resolved_at = now
                logger.info("Incident %s resolved (endpoint %s)", open_incident.id, endpoint.id)
                return open_incident.id, NotificationEvent.INCIDENT_RESOLVED.value
            return None

        # --- failure ---
        if endpoint.consecutive_failures == 0:
            endpoint.failing_since = now
        endpoint.consecutive_failures += 1
        endpoint.current_status = "down"

        if open_incident is not None:  # ongoing outage: never create a duplicate
            open_incident.failed_checks += 1
            open_incident.last_status_code = outcome.status_code
            return None

        if endpoint.consecutive_failures >= endpoint.failure_threshold:
            incident = self.incidents.add(
                Incident(
                    endpoint_id=endpoint.id,
                    status=IncidentStatus.OPEN.value,
                    started_at=endpoint.failing_since or now,
                    failure_reason=outcome.error_message,
                    error_type=outcome.error_type,
                    last_status_code=outcome.status_code,
                    failed_checks=endpoint.consecutive_failures,
                )
            )
            logger.warning("Incident %s opened (endpoint %s)", incident.id, endpoint.id)
            return incident.id, NotificationEvent.INCIDENT_OPENED.value
        return None
