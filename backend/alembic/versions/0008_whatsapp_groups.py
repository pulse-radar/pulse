"""WhatsApp groups linked to teams/projects (daily digest).

Revision ID: 0008_whatsapp_groups
Revises: 0007_whatsapp
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_whatsapp_groups"
down_revision: str | None = "0007_whatsapp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "whatsapp_group_links",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("group_jid", sa.String(64), nullable=False),
        sa.Column("group_name", sa.String(200), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("digest_hour", sa.Integer(), nullable=False, server_default="9"),
        sa.Column("digest_minute", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("weekdays_only", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="America/Sao_Paulo"),
        sa.Column("last_digest_on", sa.Date(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "target_type", "target_id", name="uq_whatsapp_group_target"),
    )
    op.create_index("ix_whatsapp_group_links_organization_id", "whatsapp_group_links", ["organization_id"])
    op.create_index("ix_whatsapp_group_links_target_id", "whatsapp_group_links", ["target_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text('ALTER TABLE public."whatsapp_group_links" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    op.drop_index("ix_whatsapp_group_links_target_id", table_name="whatsapp_group_links")
    op.drop_index("ix_whatsapp_group_links_organization_id", table_name="whatsapp_group_links")
    op.drop_table("whatsapp_group_links")
