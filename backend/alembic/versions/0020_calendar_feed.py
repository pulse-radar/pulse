"""Private calendar link (ICS) per person and workspace.

Revision ID: 0020_calendar_feed
Revises: 0019_web_push
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_calendar_feed"
down_revision: str | None = "0019_web_push"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("memberships") as batch:
        batch.add_column(sa.Column("calendar_token_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("calendar_token_created_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_unique_constraint("uq_memberships_calendar_token_hash", ["calendar_token_hash"])


def downgrade() -> None:
    with op.batch_alter_table("memberships") as batch:
        batch.drop_constraint("uq_memberships_calendar_token_hash", type_="unique")
        batch.drop_column("calendar_token_created_at")
        batch.drop_column("calendar_token_hash")
