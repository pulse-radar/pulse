"""Attachments: evolve task_attachments to also serve comments and projects.

The table already existed (unused). Changes are additive: task_id becomes optional
(project attachments have no task), plus comment_id, project_id, sha256 (dedupe /
integrity), extension and deleted_at (soft delete keeps the audit trail).

Revision ID: 0014_attachments
Revises: 0013_weekly_report
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_attachments"
down_revision: str | None = "0013_weekly_report"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("task_attachments") as batch:
        batch.alter_column("task_id", existing_type=sa.Uuid(), nullable=True)
        batch.add_column(sa.Column("comment_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("project_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("sha256", sa.String(64), nullable=True))
        batch.add_column(sa.Column("extension", sa.String(16), nullable=True))
        batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key(
            "fk_task_attachments_comment_id", "task_comments", ["comment_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_foreign_key(
            "fk_task_attachments_project_id", "projects", ["project_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_check_constraint(
            "ck_task_attachments_owner", "(task_id IS NOT NULL) OR (project_id IS NOT NULL)"
        )
    op.create_index("ix_task_attachments_comment_id", "task_attachments", ["comment_id"])
    op.create_index("ix_task_attachments_project_id", "task_attachments", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_task_attachments_project_id", table_name="task_attachments")
    op.drop_index("ix_task_attachments_comment_id", table_name="task_attachments")
    with op.batch_alter_table("task_attachments") as batch:
        batch.drop_constraint("ck_task_attachments_owner", type_="check")
        batch.drop_constraint("fk_task_attachments_project_id", type_="foreignkey")
        batch.drop_constraint("fk_task_attachments_comment_id", type_="foreignkey")
        batch.drop_column("deleted_at")
        batch.drop_column("extension")
        batch.drop_column("sha256")
        batch.drop_column("project_id")
        batch.drop_column("comment_id")
        batch.alter_column("task_id", existing_type=sa.Uuid(), nullable=False)
