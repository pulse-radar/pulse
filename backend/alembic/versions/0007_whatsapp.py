"""WhatsApp reminders: verified user numbers + private schema for the session store.

The embedded WhatsApp client (neonize/whatsmeow) creates its own `whatsmeow_*` tables
holding the device's encryption keys. They must never be reachable through Supabase's
auto-generated Data API, so:

- they live in a dedicated schema (not exposed by the Data API) that `anon` and
  `authenticated` cannot use;
- default privileges for tables the backend role creates in `public` are revoked from
  those roles, so even a table created there by mistake is not readable by them
  (the app also enables RLS on any stray `whatsmeow_*` table at startup).

Revision ID: 0007_whatsapp
Revises: 0006_password_reset
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_whatsapp"
down_revision: str | None = "0006_password_reset"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SESSION_SCHEMA = "whatsapp_session"


def _api_roles() -> list[str]:
    rows = op.get_bind().execute(
        sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
    )
    return [r[0] for r in rows]


def upgrade() -> None:
    op.add_column("users", sa.Column("whatsapp_phone", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("whatsapp_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "whatsapp_verifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_whatsapp_verifications_user_id", "whatsapp_verifications", ["user_id"])

    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(sa.text('ALTER TABLE public."whatsapp_verifications" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'CREATE SCHEMA IF NOT EXISTS "{SESSION_SCHEMA}"'))
    op.execute(sa.text(f'REVOKE ALL ON SCHEMA "{SESSION_SCHEMA}" FROM PUBLIC'))
    roles = _api_roles()
    if roles:
        who = ", ".join(f'"{r}"' for r in roles)
        op.execute(sa.text(f'REVOKE ALL ON SCHEMA "{SESSION_SCHEMA}" FROM {who}'))
        op.execute(sa.text(f'ALTER DEFAULT PRIVILEGES IN SCHEMA "{SESSION_SCHEMA}" REVOKE ALL ON TABLES FROM {who}'))
        op.execute(sa.text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {who}"))
        op.execute(sa.text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {who}"))


def downgrade() -> None:
    op.drop_index("ix_whatsapp_verifications_user_id", table_name="whatsapp_verifications")
    op.drop_table("whatsapp_verifications")
    op.drop_column("users", "whatsapp_verified_at")
    op.drop_column("users", "whatsapp_phone")
    # The session schema is kept on downgrade: dropping it would unpair the WhatsApp number.
