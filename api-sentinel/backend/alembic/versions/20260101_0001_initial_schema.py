"""Initial schema: users, endpoints, tags, check results, incidents, notification logs.

Revision ID: 0001
Revises:
Create Date: 2026-01-01 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("alert_email", sa.String(255), nullable=True),
        sa.Column("email_alerts_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "monitored_endpoints",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("method", sa.String(8), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("expected_status", sa.String(100), nullable=False),
        sa.Column("headers_encrypted", sa.Text(), nullable=True),
        sa.Column("request_body", sa.Text(), nullable=True),
        sa.Column("failure_threshold", sa.Integer(), nullable=False),
        sa.Column("is_paused", sa.Boolean(), nullable=False),
        sa.Column("current_status", sa.String(16), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("failing_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status_code", sa.Integer(), nullable=True),
        sa.Column("last_response_time_ms", sa.Float(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_monitored_endpoints"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_monitored_endpoints_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("user_id", "name", name="uq_monitored_endpoints_user_id_name"),
        sa.CheckConstraint(
            "method IN ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS')",
            name="ck_monitored_endpoints_method_valid",
        ),
        sa.CheckConstraint("interval_seconds > 0", name="ck_monitored_endpoints_interval_positive"),
        sa.CheckConstraint("timeout_seconds > 0", name="ck_monitored_endpoints_timeout_positive"),
        sa.CheckConstraint("failure_threshold >= 1", name="ck_monitored_endpoints_threshold_positive"),
        sa.CheckConstraint(
            "current_status IN ('unknown','up','down')", name="ck_monitored_endpoints_status_valid"
        ),
    )
    op.create_index("ix_monitored_endpoints_user_id", "monitored_endpoints", ["user_id"])
    op.create_index("ix_monitored_endpoints_due", "monitored_endpoints", ["is_paused", "next_check_at"])

    op.create_table(
        "endpoint_tags",
        sa.Column("endpoint_id", sa.Integer(), nullable=False),
        sa.Column("tag", sa.String(32), nullable=False),
        sa.PrimaryKeyConstraint("endpoint_id", "tag", name="pk_endpoint_tags"),
        sa.ForeignKeyConstraint(
            ["endpoint_id"],
            ["monitored_endpoints.id"],
            name="fk_endpoint_tags_endpoint_id_monitored_endpoints",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_endpoint_tags_tag", "endpoint_tags", ["tag"])

    op.create_table(
        "check_results",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("endpoint_id", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("response_time_ms", sa.Float(), nullable=True),
        sa.Column("error_type", sa.String(32), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_check_results"),
        sa.ForeignKeyConstraint(
            ["endpoint_id"],
            ["monitored_endpoints.id"],
            name="fk_check_results_endpoint_id_monitored_endpoints",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_check_results_endpoint_id_checked_at", "check_results", ["endpoint_id", "checked_at"]
    )
    op.create_index("ix_check_results_checked_at", "check_results", ["checked_at"])

    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("endpoint_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.String(500), nullable=True),
        sa.Column("error_type", sa.String(32), nullable=True),
        sa.Column("last_status_code", sa.Integer(), nullable=True),
        sa.Column("failed_checks", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_incidents"),
        sa.ForeignKeyConstraint(
            ["endpoint_id"],
            ["monitored_endpoints.id"],
            name="fk_incidents_endpoint_id_monitored_endpoints",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("status IN ('open','resolved')", name="ck_incidents_status_valid"),
    )
    op.create_index("ix_incidents_endpoint_id_started_at", "incidents", ["endpoint_id", "started_at"])
    op.create_index("ix_incidents_status", "incidents", ["status"])
    op.create_index(
        "uq_incidents_one_open_per_endpoint",
        "incidents",
        ["endpoint_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    op.create_table(
        "notification_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("endpoint_id", sa.Integer(), nullable=True),
        sa.Column("incident_id", sa.Integer(), nullable=True),
        sa.Column("endpoint_name", sa.String(100), nullable=True),
        sa.Column("event", sa.String(32), nullable=False),
        sa.Column("recipient", sa.String(255), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_notification_logs"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_notification_logs_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["endpoint_id"],
            ["monitored_endpoints.id"],
            name="fk_notification_logs_endpoint_id_monitored_endpoints",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_notification_logs_incident_id_incidents",
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_notification_logs_user_id_created_at", "notification_logs", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("notification_logs")
    op.drop_table("incidents")
    op.drop_table("check_results")
    op.drop_table("endpoint_tags")
    op.drop_table("monitored_endpoints")
    op.drop_table("users")
