"""Manager approval for tasks.

Revision ID: 0018_task_approval
Revises: 0017_app_errors
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_task_approval"
down_revision: str | None = "0017_app_errors"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("approval_status", sa.String(16), nullable=True))  # PENDING | APPROVED | REJECTED
        batch.add_column(sa.Column("approval_note", sa.String(1000), nullable=True))
        batch.add_column(sa.Column("approval_requested_by", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("approval_requested_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("approval_decided_by", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("approval_decided_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_tasks_approval_requested_by", "users", ["approval_requested_by"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_tasks_approval_decided_by", "users", ["approval_decided_by"], ["id"], ondelete="SET NULL")
    op.create_index("ix_tasks_org_approval_status", "tasks", ["organization_id", "approval_status"])


def downgrade() -> None:
    op.drop_index("ix_tasks_org_approval_status", table_name="tasks")
    with op.batch_alter_table("tasks") as batch:
        batch.drop_constraint("fk_tasks_approval_decided_by", type_="foreignkey")
        batch.drop_constraint("fk_tasks_approval_requested_by", type_="foreignkey")
        for col in (
            "approval_decided_at",
            "approval_decided_by",
            "approval_requested_at",
            "approval_requested_by",
            "approval_note",
            "approval_status",
            "requires_approval",
        ):
            batch.drop_column(col)
