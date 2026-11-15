"""Smart Import persistence (Phase 05).

Only operational metadata, the extracted text and the editable preview are kept
in PostgreSQL. Original binaries live in the StorageProvider and are removed
according to docs/IMPORT-RETENTION.md.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.domain.enums import ImportItemResult, ImportStatus
from app.models.base import TenantMixin, TimestampMixin, UUIDMixin


class ImportJob(UUIDMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "import_jobs"
    __table_args__ = (
        Index("ix_import_jobs_status_next_attempt", "status", "next_attempt_at"),
        UniqueConstraint(
            "organization_id", "confirm_idempotency_key", name="uq_import_job_confirm_key"
        ),
    )

    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=ImportStatus.UPLOADED.value, nullable=False, index=True
    )

    # File metadata (the binary itself is in the StorageProvider)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    detected_mime: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Interpretation context — always explicit, never implicit "server today"
    default_project_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    reference_date: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    options_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    extraction_meta_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    interpreter: Mapped[str | None] = mapped_column(String(64), nullable=True)
    warnings_json: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Worker bookkeeping
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Confirmation
    confirm_idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    file_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportItem(UUIDMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "import_items"
    __table_args__ = (UniqueConstraint("job_id", "position", name="uq_import_item_job_position"),)

    job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    selected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    data_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    provenance_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    mentions_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    warnings_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    duplicates_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    duplicate_decision: Mapped[str | None] = mapped_column(String(24), nullable=True)

    source_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    raw_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

    result_status: Mapped[str] = mapped_column(
        String(24), default=ImportItemResult.PENDING.value, nullable=False
    )
    created_task_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    result_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
