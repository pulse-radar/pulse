"""Phase 05: smart import jobs and items

Revision ID: 0004_phase05_smart_import
Revises: 0003_phase04_calendar_notif
Create Date: 2026-11-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase05_smart_import"
down_revision: str | None = "0003_phase04_calendar_notif"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "import_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_type", sa.String(16), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=True),
        sa.Column("detected_mime", sa.String(100), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("file_sha256", sa.String(64), nullable=True),
        sa.Column("storage_key", sa.String(500), nullable=True),
        sa.Column(
            "default_project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reference_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("options_json", sa.JSON(), nullable=True),
        sa.Column("extraction_meta_json", sa.JSON(), nullable=True),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column("interpreter", sa.String(64), nullable=True),
        sa.Column("warnings_json", sa.JSON(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("confirm_idempotency_key", sa.String(100), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_purged_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.UniqueConstraint(
            "organization_id", "confirm_idempotency_key", name="uq_import_job_confirm_key"
        ),
    )
    op.create_index("ix_import_jobs_organization_id", "import_jobs", ["organization_id"])
    op.create_index("ix_import_jobs_created_by", "import_jobs", ["created_by"])
    op.create_index("ix_import_jobs_status", "import_jobs", ["status"])
    op.create_index("ix_import_jobs_file_sha256", "import_jobs", ["file_sha256"])
    op.create_index("ix_import_jobs_status_next_attempt", "import_jobs", ["status", "next_attempt_at"])

    op.create_table(
        "import_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("selected", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("data_json", sa.JSON(), nullable=False),
        sa.Column("provenance_json", sa.JSON(), nullable=True),
        sa.Column("mentions_json", sa.JSON(), nullable=True),
        sa.Column("warnings_json", sa.JSON(), nullable=True),
        sa.Column("duplicates_json", sa.JSON(), nullable=True),
        sa.Column("duplicate_decision", sa.String(24), nullable=True),
        sa.Column("source_ref", sa.String(120), nullable=True),
        sa.Column("raw_excerpt", sa.Text(), nullable=True),
        sa.Column("result_status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column(
            "created_task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("result_error", sa.String(500), nullable=True),
        *_ts(),
        sa.UniqueConstraint("job_id", "position", name="uq_import_item_job_position"),
    )
    op.create_index("ix_import_items_organization_id", "import_items", ["organization_id"])
    op.create_index("ix_import_items_job_id", "import_items", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_import_items_job_id", table_name="import_items")
    op.drop_index("ix_import_items_organization_id", table_name="import_items")
    op.drop_table("import_items")
    op.drop_index("ix_import_jobs_status_next_attempt", table_name="import_jobs")
    op.drop_index("ix_import_jobs_file_sha256", table_name="import_jobs")
    op.drop_index("ix_import_jobs_status", table_name="import_jobs")
    op.drop_index("ix_import_jobs_created_by", table_name="import_jobs")
    op.drop_index("ix_import_jobs_organization_id", table_name="import_jobs")
    op.drop_table("import_jobs")
