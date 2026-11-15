"""Member profile: phone, photo, department; WhatsApp confirmation by reply.

Revision ID: 0010_member_profile
Revises: 0009_whatsapp_inbound
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_member_profile"
down_revision: str | None = "0009_whatsapp_inbound"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("phone", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("avatar_key", sa.String(200), nullable=True))
    op.add_column("memberships", sa.Column("department", sa.String(120), nullable=True))
    op.add_column(
        "whatsapp_verifications", sa.Column("method", sa.String(8), nullable=False, server_default="CODE")
    )
    op.add_column(
        "whatsapp_verifications",
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE", name="fk_whatsapp_verifications_org"),
            nullable=True,
        ),
    )
    op.create_index("ix_whatsapp_verifications_phone", "whatsapp_verifications", ["phone"])


def downgrade() -> None:
    op.drop_index("ix_whatsapp_verifications_phone", table_name="whatsapp_verifications")
    op.drop_constraint("fk_whatsapp_verifications_org", "whatsapp_verifications", type_="foreignkey")
    op.drop_column("whatsapp_verifications", "organization_id")
    op.drop_column("whatsapp_verifications", "method")
    op.drop_column("memberships", "department")
    op.drop_column("users", "avatar_key")
    op.drop_column("users", "phone")
