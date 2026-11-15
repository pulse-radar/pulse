"""WhatsApp inbound messages (create tasks by message).

Revision ID: 0009_whatsapp_inbound
Revises: 0008_whatsapp_groups
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_whatsapp_inbound"
down_revision: str | None = "0008_whatsapp_groups"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "whatsapp_org_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="SET NULL", name="fk_users_whatsapp_org_id"),
            nullable=True,
        ),
    )
    op.create_table(
        "whatsapp_inbound_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("message_id", sa.String(128), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("message_id", name="uq_whatsapp_inbound_message_id"),
    )
    op.create_index("ix_whatsapp_inbound_messages_user_id", "whatsapp_inbound_messages", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text('ALTER TABLE public."whatsapp_inbound_messages" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    op.drop_index("ix_whatsapp_inbound_messages_user_id", table_name="whatsapp_inbound_messages")
    op.drop_table("whatsapp_inbound_messages")
    op.drop_constraint("fk_users_whatsapp_org_id", "users", type_="foreignkey")
    op.drop_column("users", "whatsapp_org_id")
