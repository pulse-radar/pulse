"""Enable Row Level Security (no policies) on every PULSE table.

Managed Postgres providers such as Supabase expose the `public` schema through an
auto-generated REST API (PostgREST) for the `anon`/`authenticated` roles. PULSE never
uses that API: all access goes through the FastAPI backend, which connects as the
table owner (owners bypass RLS unless FORCE is set). Enabling RLS without policies
therefore denies the auto-generated API while keeping the backend unaffected.

Revision ID: 0005_enable_rls_hardening
Revises: 0004_phase05_smart_import
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_enable_rls_hardening"
down_revision: str | None = "0004_phase05_smart_import"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> list[str]:
    bind = op.get_bind()
    names = sa.inspect(bind).get_table_names(schema="public")
    return [n for n in names if n != "alembic_version"]


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for name in _tables():
        op.execute(sa.text(f'ALTER TABLE public."{name}" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for name in _tables():
        op.execute(sa.text(f'ALTER TABLE public."{name}" DISABLE ROW LEVEL SECURITY'))
