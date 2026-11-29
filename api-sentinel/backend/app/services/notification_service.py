"""Email alerting (SMTP) with an audit log of every delivery attempt."""

from __future__ import annotations

import html
import logging
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.enums import NotificationEvent, NotificationStatus
from app.models import Incident, MonitoredEndpoint, NotificationLog, User
from app.repositories.notification_repository import NotificationRepository
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

EmailSender = Callable[[Settings, str, str, str, str], None]


def _single_line(value: str) -> str:
    return " ".join(value.split())


def send_email(settings: Settings, to_addr: str, subject: str, text_body: str, html_body: str) -> None:
    """Send a multipart email through the configured SMTP server."""
    message = EmailMessage()
    message["Subject"] = _single_line(subject)  # header injection guard (also enforced by EmailMessage)
    message["From"] = settings.smtp_from_email
    message["To"] = to_addr
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    if settings.smtp_use_ssl:
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds, context=context
        )
    else:
        client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds)
    with client as smtp:
        if settings.smtp_use_tls and not settings.smtp_use_ssl:
            smtp.starttls(context=context)
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def _fmt_time(value) -> str:  # type: ignore[no-untyped-def]
    return value.strftime("%Y-%m-%d %H:%M:%S UTC") if value else "-"


def _fmt_duration(seconds: int) -> str:
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def build_incident_message(
    settings: Settings, endpoint: MonitoredEndpoint, incident: Incident, event: str
) -> tuple[str, str, str]:
    """Return ``(subject, text_body, html_body)``. User-controlled values are HTML-escaped."""
    recovered = event == NotificationEvent.INCIDENT_RESOLVED.value
    headline = "RECOVERED" if recovered else "DOWN"
    subject = f"[{settings.app_name}] {headline}: {endpoint.name}"
    rows = [
        ("Endpoint", endpoint.name),
        ("URL", f"{endpoint.method} {endpoint.url}"),
        ("Status", "Recovered" if recovered else "Unhealthy"),
        ("Failure reason", incident.failure_reason or "Unknown"),
        ("Incident started", _fmt_time(incident.started_at)),
    ]
    if recovered:
        rows.append(("Recovered at", _fmt_time(incident.resolved_at)))
        rows.append(("Downtime", _fmt_duration(incident.duration_seconds())))
    else:
        rows.append(("Failed checks", str(incident.failed_checks)))
    rows.append(("Incident ID", f"#{incident.id}"))
    link = f"{settings.frontend_url}/incidents"

    text_body = "\n".join(f"{label}: {value}" for label, value in rows) + f"\n\nView incidents: {link}\n"
    color = "#16a34a" if recovered else "#dc2626"
    table = "".join(
        f"<tr><td style='padding:6px 12px;color:#64748b'>{html.escape(label)}</td>"
        f"<td style='padding:6px 12px'>{html.escape(value)}</td></tr>"
        for label, value in rows
    )
    html_body = (
        "<div style='font-family:Arial,sans-serif;max-width:560px'>"
        f"<h2 style='color:{color}'>{headline}: {html.escape(endpoint.name)}</h2>"
        f"<table style='border-collapse:collapse'>{table}</table>"
        f"<p><a href='{html.escape(link)}'>View incidents</a></p></div>"
    )
    return subject, text_body, html_body


class NotificationService:
    def __init__(
        self, db: Session, *, settings: Settings | None = None, sender: EmailSender = send_email
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.sender = sender
        self.logs = NotificationRepository(db)

    @staticmethod
    def recipient_for(user: User) -> str:
        return user.alert_email or user.email

    def notify_incident_event(self, incident_id: int, event: str) -> NotificationLog | None:
        incident = self.db.get(Incident, incident_id)
        if incident is None:
            return None
        endpoint = self.db.get(MonitoredEndpoint, incident.endpoint_id)
        if endpoint is None:
            return None
        user = self.db.get(User, endpoint.user_id)
        if user is None:
            return None

        if not user.email_alerts_enabled:
            return self._record(
                user,
                event,
                endpoint,
                incident,
                None,
                NotificationStatus.SKIPPED,
                "Email alerts disabled by user",
            )
        subject, text_body, html_body = build_incident_message(self.settings, endpoint, incident, event)
        return self._deliver(user, event, endpoint, incident, subject, text_body, html_body)

    def send_test(self, user: User) -> NotificationLog:
        subject = f"[{self.settings.app_name}] Test notification"
        text_body = "This is a test alert from API Sentinel. Your email notifications are working."
        html_body = f"<p>{html.escape(text_body)}</p>"
        return self._deliver(user, NotificationEvent.TEST.value, None, None, subject, text_body, html_body)

    # ------------------------------------------------------------------ internals
    def _deliver(
        self,
        user: User,
        event: str,
        endpoint: MonitoredEndpoint | None,
        incident: Incident | None,
        subject: str,
        text_body: str,
        html_body: str,
    ) -> NotificationLog:
        recipient = self.recipient_for(user)
        if not self.settings.smtp_configured:
            return self._record(
                user,
                event,
                endpoint,
                incident,
                recipient,
                NotificationStatus.SKIPPED,
                "SMTP is not configured",
            )
        try:
            self.sender(self.settings, recipient, subject, text_body, html_body)
        except Exception as exc:  # network/auth errors must not crash the worker
            logger.warning("Alert email failed: %s", type(exc).__name__)
            return self._record(
                user,
                event,
                endpoint,
                incident,
                recipient,
                NotificationStatus.FAILED,
                f"{type(exc).__name__}: {exc}",
            )
        return self._record(user, event, endpoint, incident, recipient, NotificationStatus.SENT, None)

    def _record(
        self,
        user: User,
        event: str,
        endpoint: MonitoredEndpoint | None,
        incident: Incident | None,
        recipient: str | None,
        status: NotificationStatus,
        error: str | None,
    ) -> NotificationLog:
        log = self.logs.add(
            NotificationLog(
                user_id=user.id,
                endpoint_id=endpoint.id if endpoint else None,
                incident_id=incident.id if incident else None,
                endpoint_name=endpoint.name if endpoint else None,
                event=event,
                recipient=recipient,
                status=status.value,
                error=error[:500] if error else None,
                created_at=utcnow(),
            )
        )
        self.db.commit()
        return log
