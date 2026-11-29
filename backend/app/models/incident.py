from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UTCDateTime
from app.utils.time import utcnow


class Incident(TimestampMixin, Base):
    """A continuous outage of one endpoint, from first failure until recovery."""

    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint("status IN ('open','resolved')", name="ck_incidents_status_valid"),
        Index("ix_incidents_endpoint_id_started_at", "endpoint_id", "started_at"),
        Index("ix_incidents_status", "status"),
        # Guarantees at most ONE open incident per endpoint, even under races.
        Index(
            "uq_incidents_one_open_per_endpoint",
            "endpoint_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    endpoint_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_endpoints.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    failure_reason: Mapped[str | None] = mapped_column(String(500))
    error_type: Mapped[str | None] = mapped_column(String(32))
    last_status_code: Mapped[int | None] = mapped_column(Integer)
    failed_checks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    def duration_seconds(self, now: datetime | None = None) -> int:
        end = self.resolved_at or now or utcnow()
        return max(0, int((end - self.started_at).total_seconds()))
