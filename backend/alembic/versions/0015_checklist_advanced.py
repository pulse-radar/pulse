"""Checklist items: optional due date and required flag.

Revision ID: 0015_checklist_advanced
Revises: 0014_attachments
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_checklist_advanced"
down_revision: str | None = "0014_attachments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("task_checklists", sa.Column("due_date", sa.Date(), nullable=True))
    op.add_column("task_checklists", sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("task_checklists", "is_required")
    op.drop_column("task_checklists", "due_date")
