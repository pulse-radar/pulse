"""Recurring tasks.

Revision ID: 0011_recurring_tasks
Revises: 0010_member_profile
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_recurring_tasks"
down_revision: str | None = "0010_member_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("recurrence", sa.String(40), nullable=True))
    op.add_column(
        "tasks",
        sa.Column(
            "recurrence_next_id",
            sa.Uuid(),
            sa.ForeignKey("tasks.id", ondelete="SET NULL", name="fk_tasks_recurrence_next_id"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_constraint("fk_tasks_recurrence_next_id", "tasks", type_="foreignkey")
    op.drop_column("tasks", "recurrence_next_id")
    op.drop_column("tasks", "recurrence")
