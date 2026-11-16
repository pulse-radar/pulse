"""Errors seen in the app (browser) and API 500s, grouped by fingerprint.

Revision ID: 0017_app_errors
Revises: 0016_template_kinds
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_app_errors"
down_revision: str | None = "0016_template_kinds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_errors",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("message", sa.String(2000), nullable=False),
        sa.Column("stack", sa.Text(), nullable=True),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("release", sa.String(40), nullable=True),
        sa.Column("count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_app_errors_organization_id", "app_errors", ["organization_id"])
    op.create_index("ix_app_errors_org_fingerprint", "app_errors", ["organization_id", "fingerprint"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text('ALTER TABLE public."app_errors" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    op.drop_table("app_errors")
