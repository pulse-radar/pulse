"""Automatic capture: Gmail, Google Drive, Google Agenda and meetings.

Revision ID: 0022_auto_capture
Revises: 0021_mfa
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_auto_capture"
down_revision: str | None = "0021_mfa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("capture_connections", "capture_channels", "capture_events")


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "capture_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False, server_default="AUTO"),
        sa.Column("default_project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("google_email", sa.String(255), nullable=True),
        sa.Column("google_refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("google_access_token_enc", sa.Text(), nullable=True),
        sa.Column("google_access_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("google_scopes", sa.String(1000), nullable=True),
        sa.Column("google_status", sa.String(16), nullable=False, server_default="DISCONNECTED"),
        sa.Column("google_error", sa.String(500), nullable=True),
        sa.Column("gmail_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("gmail_label", sa.String(100), nullable=False, server_default="PULSE"),
        sa.Column("gmail_label_id", sa.String(100), nullable=True),
        sa.Column("gmail_history_id", sa.String(40), nullable=True),
        sa.Column("gmail_watch_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("drive_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("drive_folder_id", sa.String(200), nullable=True),
        sa.Column("drive_folder_name", sa.String(255), nullable=True),
        sa.Column("drive_page_token", sa.String(200), nullable=True),
        sa.Column("meet_notes_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("calendar_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("calendar_id", sa.String(255), nullable=False, server_default="primary"),
        sa.Column("calendar_keyword", sa.String(60), nullable=True),
        sa.Column("calendar_sync_token", sa.String(500), nullable=True),
        sa.Column("meeting_token_hash", sa.String(64), nullable=True),
        sa.Column("meeting_token_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_capture_connection_org_user"),
        sa.UniqueConstraint("meeting_token_hash", name="uq_capture_connections_meeting_token_hash"),
    )
    op.create_index("ix_capture_connections_organization_id", "capture_connections", ["organization_id"])
    op.create_index("ix_capture_connections_user_id", "capture_connections", ["user_id"])

    op.create_table(
        "capture_channels",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "connection_id", sa.Uuid(), sa.ForeignKey("capture_connections.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("channel_id", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(255), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        *_ts(),
        sa.UniqueConstraint("channel_id", name="uq_capture_channels_channel_id"),
    )
    op.create_index("ix_capture_channels_connection_id", "capture_channels", ["connection_id"])

    op.create_table(
        "capture_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "connection_id", sa.Uuid(), sa.ForeignKey("capture_connections.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=True),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column("link", sa.String(1000), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="QUEUED"),
        sa.Column("import_job_id", sa.Uuid(), sa.ForeignKey("import_jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tasks_created", sa.Integer(), nullable=False, server_default="0"),
        *_ts(),
        sa.UniqueConstraint("connection_id", "source", "external_id", name="uq_capture_event_source_external"),
    )
    op.create_index("ix_capture_events_organization_id", "capture_events", ["organization_id"])
    op.create_index("ix_capture_events_connection_id", "capture_events", ["connection_id"])
    op.create_index("ix_capture_events_import_job_id", "capture_events", ["import_job_id"])

    if op.get_bind().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(sa.text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    op.drop_table("capture_events")
    op.drop_table("capture_channels")
    op.drop_table("capture_connections")
