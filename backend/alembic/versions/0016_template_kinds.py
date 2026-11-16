"""Templates: kind (PROJECT/TASK) and archiving.

Revision ID: 0016_template_kinds
Revises: 0015_checklist_advanced
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_template_kinds"
down_revision: str | None = "0015_checklist_advanced"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("project_templates", sa.Column("kind", sa.String(16), nullable=False, server_default="PROJECT"))
    op.add_column("project_templates", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_project_templates_org_kind", "project_templates", ["organization_id", "kind"])


def downgrade() -> None:
    op.drop_index("ix_project_templates_org_kind", table_name="project_templates")
    op.drop_column("project_templates", "archived_at")
    op.drop_column("project_templates", "kind")
