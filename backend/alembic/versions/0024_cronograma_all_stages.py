"""Cronogramas: by default every future stage becomes a task as soon as the schedule appears.

Revision ID: 0024_cronograma_all_stages
Revises: 0023_capture_cronogramas
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_cronograma_all_stages"
down_revision: str | None = "0023_capture_cronogramas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("capture_connections") as batch:
        batch.alter_column("cronograma_horizon_days", server_default="0", existing_type=sa.Integer())
    # Connections that have not turned the schedules on yet get the new default.
    op.execute(sa.text("UPDATE capture_connections SET cronograma_horizon_days = 0 WHERE cronograma_enabled = false"))


def downgrade() -> None:
    with op.batch_alter_table("capture_connections") as batch:
        batch.alter_column("cronograma_horizon_days", server_default="7", existing_type=sa.Integer())
