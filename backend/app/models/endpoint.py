from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime


class MonitoredEndpoint(TimestampMixin, Base):
    __tablename__ = "monitored_endpoints"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_monitored_endpoints_user_id_name"),
        CheckConstraint(
            "method IN ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS')",
            name="ck_monitored_endpoints_method_valid",
        ),
        CheckConstraint("interval_seconds > 0", name="ck_monitored_endpoints_interval_positive"),
        CheckConstraint("timeout_seconds > 0", name="ck_monitored_endpoints_timeout_positive"),
        CheckConstraint("failure_threshold >= 1", name="ck_monitored_endpoints_threshold_positive"),
        CheckConstraint(
            "current_status IN ('unknown','up','down')",
            name="ck_monitored_endpoints_status_valid",
        ),
        Index("ix_monitored_endpoints_user_id", "user_id"),
        # Used by the scheduler to find endpoints that are due for a check.
        Index("ix_monitored_endpoints_due", "is_paused", "next_check_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # --- Configuration -----------------------------------------------------
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    method: Mapped[str] = mapped_column(String(8), default="GET", nullable=False)
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_status: Mapped[str] = mapped_column(String(100), default="200-299", nullable=False)
    headers_encrypted: Mapped[str | None] = mapped_column(Text)  # Fernet-encrypted JSON
    request_body: Mapped[str | None] = mapped_column(Text)
    failure_threshold: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # --- Runtime state (denormalised from the latest checks for fast dashboards)
    current_status: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failing_since: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    next_check_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_status_code: Mapped[int | None] = mapped_column(Integer)
    last_response_time_ms: Mapped[float | None] = mapped_column(Float)

    tag_rows: Mapped[list[EndpointTag]] = relationship(
        back_populates="endpoint",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    @property
    def tags(self) -> list[str]:
        return sorted(row.tag for row in self.tag_rows)

    @property
    def display_status(self) -> str:
        return "paused" if self.is_paused else self.current_status

    def __repr__(self) -> str:
        return f"<MonitoredEndpoint id={self.id} name={self.name!r}>"


class EndpointTag(Base):
    __tablename__ = "endpoint_tags"
    __table_args__ = (Index("ix_endpoint_tags_tag", "tag"),)

    endpoint_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_endpoints.id", ondelete="CASCADE"), primary_key=True
    )
    tag: Mapped[str] = mapped_column(String(32), primary_key=True)

    endpoint: Mapped[MonitoredEndpoint] = relationship(back_populates="tag_rows")
