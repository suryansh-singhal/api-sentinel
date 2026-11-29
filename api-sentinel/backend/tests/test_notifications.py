"""Alert e-mails: content, delivery logging, and graceful behaviour without SMTP."""

from __future__ import annotations

import dataclasses

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Incident, NotificationLog
from app.services.notification_service import NotificationService, build_incident_message
from app.utils.time import utcnow
from tests.conftest import make_endpoint, make_user


def smtp_settings():
    return dataclasses.replace(get_settings(), smtp_host="smtp.test", smtp_from_email="alerts@sentinel.test")


class RecordingSender:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, str, str, str]] = []
        self.fail = fail

    def __call__(self, settings, to_addr, subject, text_body, html_body) -> None:  # noqa: ANN001
        if self.fail:
            raise ConnectionRefusedError("smtp down")
        self.sent.append((to_addr, subject, text_body, html_body))


def open_incident(db: Session, name: str = "Payments <b>API</b>"):
    user = make_user(db)
    endpoint = make_endpoint(db, user, name=name)
    incident = Incident(
        endpoint_id=endpoint.id,
        status="open",
        started_at=utcnow(),
        failure_reason="Connection failed: <script>alert(1)</script>",
        failed_checks=3,
    )
    db.add(incident)
    db.commit()
    return user, endpoint, incident


def test_message_contains_required_details_and_escapes_html(db: Session) -> None:
    _, endpoint, incident = open_incident(db)
    subject, text, html = build_incident_message(smtp_settings(), endpoint, incident, "incident_opened")
    assert "DOWN" in subject and endpoint.name in subject
    for expected in (endpoint.url, "Connection failed", f"#{incident.id}", "Failed checks: 3"):
        assert expected in text
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<b>API</b>" not in html


def test_recovery_message_has_downtime(db: Session) -> None:
    _, endpoint, incident = open_incident(db)
    incident.status, incident.resolved_at = "resolved", utcnow()
    subject, text, _ = build_incident_message(smtp_settings(), endpoint, incident, "incident_resolved")
    assert "RECOVERED" in subject and "Downtime" in text


def test_email_is_sent_and_logged(db: Session) -> None:
    user, endpoint, incident = open_incident(db)
    user.alert_email = "oncall@example.com"
    db.commit()
    sender = RecordingSender()

    log = NotificationService(db, settings=smtp_settings(), sender=sender).notify_incident_event(
        incident.id, "incident_opened"
    )
    assert log is not None and log.status == "sent"
    assert sender.sent[0][0] == "oncall@example.com"
    assert db.execute(select(NotificationLog)).scalar_one().incident_id == incident.id


def test_smtp_failure_is_recorded_not_raised(db: Session) -> None:
    _, _, incident = open_incident(db)
    log = NotificationService(db, settings=smtp_settings(), sender=RecordingSender(fail=True)).notify_incident_event(
        incident.id, "incident_opened"
    )
    assert log is not None and log.status == "failed"
    assert "smtp down" in (log.error or "")


def test_unconfigured_smtp_is_skipped(db: Session) -> None:
    _, _, incident = open_incident(db)
    sender = RecordingSender()
    log = NotificationService(db, sender=sender).notify_incident_event(incident.id, "incident_opened")
    assert log is not None and log.status == "skipped"
    assert sender.sent == []


def test_user_can_disable_alerts(db: Session) -> None:
    user, _, incident = open_incident(db)
    user.email_alerts_enabled = False
    db.commit()
    sender = RecordingSender()
    log = NotificationService(db, settings=smtp_settings(), sender=sender).notify_incident_event(
        incident.id, "incident_opened"
    )
    assert log is not None and log.status == "skipped" and sender.sent == []
