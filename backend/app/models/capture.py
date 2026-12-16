"""Automatic capture: tasks that arrive by themselves from Gmail, Drive, Agenda and meetings.

One `CaptureConnection` per person per workspace holds the Google account (refresh token
encrypted at rest), which sources are on and the incremental-sync cursors. Google push
channels (Drive/Agenda) live in `CaptureChannel`. Every external item seen is recorded once
in `CaptureEvent` (dedupe + "where did this task come from").
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDMixin


class CaptureConnection(UUIDMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "capture_connections"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", name="uq_capture_connection_org_user"),)

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # AUTO: tasks are created right away. REVIEW: they wait in "Importar tarefas" for confirmation.
    mode: Mapped[str] = mapped_column(String(16), default="AUTO", nullable=False)
    default_project_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )

    # --- Google account ---
    google_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_refresh_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    google_scopes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    google_status: Mapped[str] = mapped_column(String(16), default="DISCONNECTED", nullable=False)  # ACTIVE | ERROR
    google_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # --- Gmail: e-mails that receive a label become tasks ---
    gmail_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gmail_label: Mapped[str] = mapped_column(String(100), default="PULSE", nullable=False)
    gmail_label_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gmail_history_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    gmail_watch_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # --- Google Drive: documents placed in a folder (+ Meet notes anywhere) ---
    drive_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    drive_folder_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    drive_folder_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    drive_page_token: Mapped[str | None] = mapped_column(String(200), nullable=True)
    meet_notes_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # --- Google Agenda: events become tasks and follow the event (moved / cancelled) ---
    calendar_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    calendar_id: Mapped[str] = mapped_column(String(255), default="primary", nullable=False)
    calendar_keyword: Mapped[str | None] = mapped_column(String(60), nullable=True)
    calendar_sync_token: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # --- Cronogramas IDECAN/IDIB (cronogramas.json or the daily bulletin alertas_2026.csv) ---
    # One project per certame, one task per stage. Only one person per workspace may turn it on.
    cronograma_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cronograma_file_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cronograma_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 0 = every future stage as soon as the schedule appears; N = only stages starting within N days
    cronograma_horizon_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cronograma_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cronograma_synced_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    # --- Meetings from any tool (Zoom, Teams, Fireflies, tl;dv, Zapier/Make) by webhook ---
    meeting_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    meeting_token_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CaptureChannel(UUIDMixin, TimestampMixin, Base):
    """Google push channel (files.changes / events watch). Renewed by the tick before expiring."""

    __tablename__ = "capture_channels"

    connection_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("capture_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # DRIVE | CALENDAR | CRONOGRAMA
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CaptureEvent(UUIDMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "capture_events"
    __table_args__ = (
        UniqueConstraint("connection_id", "source", "external_id", name="uq_capture_event_source_external"),
    )

    connection_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("capture_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # GMAIL | DRIVE | MEETING | CALENDAR
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    link: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    # QUEUED | CREATED | REVIEW | UPDATED | CANCELLED | SKIPPED | FAILED
    status: Mapped[str] = mapped_column(String(16), default="QUEUED", nullable=False)
    import_job_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("import_jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    tasks_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    project_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
