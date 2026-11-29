"""Result persistence and the incident lifecycle (creation, de-duplication, recovery)."""

from __future__ import annotations

from datetime import timedelta

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import CheckErrorType
from app.models import CheckResult, Incident
from app.services.health_checker import CheckOutcome, HealthChecker
from app.services.monitoring_service import MonitoringService
from app.utils.time import utcnow
from tests.conftest import fake_resolver, make_endpoint, make_user

FAIL = CheckOutcome(
    False, 503, 120.0, CheckErrorType.UNEXPECTED_STATUS, "Expected status 200 but received 503"
)
OK = CheckOutcome(True, 200, 80.0)


class Notifications:
    def __init__(self) -> None:
        self.events: list[tuple[int, str]] = []

    def __call__(self, incident_id: int, event: str) -> None:
        self.events.append((incident_id, event))


def build_service(db: Session, handler=None, notify=None) -> MonitoringService:
    transport = httpx.MockTransport(handler or (lambda request: httpx.Response(200)))
    return MonitoringService(db, HealthChecker(transport=transport, resolver=fake_resolver), notify=notify)


def test_run_check_persists_result_and_updates_endpoint_state(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db))
    result = build_service(db).run_check(endpoint.id)

    assert result is not None and result.success is True
    stored = db.execute(select(CheckResult).where(CheckResult.endpoint_id == endpoint.id)).scalar_one()
    assert stored.status_code == 200
    assert stored.response_time_ms is not None and stored.response_time_ms >= 0
    assert stored.checked_at is not None and stored.error_message is None

    db.refresh(endpoint)
    assert endpoint.current_status == "up"
    assert endpoint.last_status_code == 200
    assert endpoint.last_checked_at is not None
    assert endpoint.consecutive_failures == 0


def test_failed_check_persists_error_details(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db))
    result = build_service(db, lambda request: httpx.Response(500)).run_check(endpoint.id)

    assert result is not None and result.success is False
    assert result.status_code == 500
    assert result.error_type == CheckErrorType.UNEXPECTED_STATUS
    assert "500" in result.error_message
    db.refresh(endpoint)
    assert endpoint.current_status == "down"
    assert endpoint.consecutive_failures == 1


def test_timeout_check_is_persisted_as_failure(db: Session) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    endpoint = make_endpoint(db, make_user(db))
    result = build_service(db, handler).run_check(endpoint.id)
    assert result is not None
    assert result.success is False and result.status_code is None
    assert result.error_type == CheckErrorType.TIMEOUT


def test_paused_or_missing_endpoint_is_not_checked(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), is_paused=True)
    service = build_service(db)
    assert service.run_check(endpoint.id) is None
    assert service.run_check(999_999) is None
    assert db.execute(select(func.count()).select_from(CheckResult)).scalar_one() == 0


def test_result_is_discarded_if_endpoint_was_paused_while_in_flight(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db))
    endpoint.is_paused = True
    db.commit()
    assert build_service(db).record_outcome(endpoint.id, OK) is None
    assert db.execute(select(func.count()).select_from(CheckResult)).scalar_one() == 0


def test_incident_opens_only_after_consecutive_failure_threshold(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), failure_threshold=3)
    notes = Notifications()
    service = build_service(db, notify=notes)

    service.record_outcome(endpoint.id, FAIL)
    service.record_outcome(endpoint.id, FAIL)
    assert db.execute(select(func.count()).select_from(Incident)).scalar_one() == 0
    assert notes.events == []

    service.record_outcome(endpoint.id, FAIL)
    incident = db.execute(select(Incident)).scalar_one()
    assert incident.status == "open"
    assert incident.failed_checks == 3
    assert incident.failure_reason == "Expected status 200 but received 503"
    assert incident.error_type == CheckErrorType.UNEXPECTED_STATUS
    assert notes.events == [(incident.id, "incident_opened")]


def test_a_success_resets_the_failure_streak(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), failure_threshold=3)
    service = build_service(db)
    for outcome in (FAIL, FAIL, OK, FAIL, FAIL):
        service.record_outcome(endpoint.id, outcome)
    assert db.execute(select(func.count()).select_from(Incident)).scalar_one() == 0


def test_ongoing_outage_never_creates_duplicate_incidents(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), failure_threshold=2)
    notes = Notifications()
    service = build_service(db, notify=notes)
    for _ in range(6):
        service.record_outcome(endpoint.id, FAIL)

    incidents = db.execute(select(Incident)).scalars().all()
    assert len(incidents) == 1
    assert incidents[0].failed_checks == 6
    assert [event for _, event in notes.events] == ["incident_opened"]  # alerted once


def test_incident_resolves_on_recovery_and_records_duration(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), failure_threshold=2)
    notes = Notifications()
    service = build_service(db, notify=notes)
    start = utcnow() - timedelta(minutes=10)

    service.record_outcome(endpoint.id, FAIL, checked_at=start)
    service.record_outcome(endpoint.id, FAIL, checked_at=start + timedelta(minutes=1))
    service.record_outcome(endpoint.id, OK, checked_at=start + timedelta(minutes=5))

    incident = db.execute(select(Incident)).scalar_one()
    assert incident.status == "resolved"
    assert incident.started_at == start  # outage began at the first failure of the streak
    assert incident.resolved_at == start + timedelta(minutes=5)
    assert incident.duration_seconds() == 300
    assert [event for _, event in notes.events] == ["incident_opened", "incident_resolved"]

    db.refresh(endpoint)
    assert endpoint.current_status == "up" and endpoint.consecutive_failures == 0


def test_new_outage_after_recovery_opens_a_new_incident(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), failure_threshold=1)
    service = build_service(db)
    for outcome in (FAIL, OK, FAIL):
        service.record_outcome(endpoint.id, outcome)
    statuses = sorted(i.status for i in db.execute(select(Incident)).scalars())
    assert statuses == ["open", "resolved"]


def test_notifier_failure_does_not_break_monitoring(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db), failure_threshold=1)

    def broken(incident_id: int, event: str) -> None:
        raise RuntimeError("queue down")

    result = build_service(db, notify=broken).record_outcome(endpoint.id, FAIL)
    assert result is not None
    assert db.execute(select(func.count()).select_from(Incident)).scalar_one() == 1
