"""Weekly management report settings.

Revision ID: 0013_weekly_report
Revises: 0012_project_templates
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_weekly_report"
down_revision: str | None = "0012_project_templates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "weekly_report_settings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("weekday", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("hour", sa.Integer(), nullable=False, server_default="17"),
        sa.Column("send_email", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("send_whatsapp", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_sent_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", name="uq_weekly_report_org"),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text('ALTER TABLE public."weekly_report_settings" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    op.drop_table("weekly_report_settings")
