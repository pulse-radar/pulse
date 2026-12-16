"""Automatic capture: IDECAN/IDIB schedules (one project per certame, one task per stage).

Revision ID: 0023_capture_cronogramas
Revises: 0022_auto_capture
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_capture_cronogramas"
down_revision: str | None = "0022_auto_capture"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("capture_connections") as batch:
        batch.add_column(sa.Column("cronograma_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("cronograma_file_id", sa.String(200), nullable=True))
        batch.add_column(sa.Column("cronograma_file_name", sa.String(255), nullable=True))
        batch.add_column(sa.Column("cronograma_horizon_days", sa.Integer(), nullable=False, server_default="7"))
        batch.add_column(sa.Column("cronograma_version", sa.String(100), nullable=True))
        batch.add_column(sa.Column("cronograma_synced_on", sa.Date(), nullable=True))
    with op.batch_alter_table("capture_events") as batch:
        batch.add_column(sa.Column("project_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_capture_events_project_id", "projects", ["project_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("capture_events") as batch:
        batch.drop_constraint("fk_capture_events_project_id", type_="foreignkey")
        batch.drop_column("project_id")
    with op.batch_alter_table("capture_connections") as batch:
        for col in ("cronograma_synced_on", "cronograma_version", "cronograma_horizon_days",
                    "cronograma_file_name", "cronograma_file_id", "cronograma_enabled"):
            batch.drop_column(col)
