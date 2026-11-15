"""Phase 03: Kanban position/version, checklists, labels, project teams, invitations

Revision ID: 0002_phase03_kanban_teams_invites
Revises: 0001_initial_foundation
Create Date: 2026-11-14 21:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_phase03_kanban_teams"
down_revision: Union[str, None] = "0001_initial_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tasks: position, version (optimistic locking), team_id
    op.add_column("tasks", sa.Column("position", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tasks", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column(
        "tasks",
        sa.Column("team_id", sa.Uuid(as_uuid=True), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_tasks_team_id", "tasks", ["team_id"])

    # Task checklists: assignee_id, completed_at
    op.add_column(
        "task_checklists",
        sa.Column("assignee_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("task_checklists", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))

    # Task labels: description + task_label_assignments
    op.add_column("task_labels", sa.Column("description", sa.String(length=255), nullable=True))

    op.create_table(
        "task_label_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Uuid(as_uuid=True), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label_id", sa.Uuid(as_uuid=True), sa.ForeignKey("task_labels.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("task_id", "label_id", name="uq_task_label_assignment"),
    )
    op.create_index("ix_task_label_assignments_organization_id", "task_label_assignments", ["organization_id"])
    op.create_index("ix_task_label_assignments_task_id", "task_label_assignments", ["task_id"])
    op.create_index("ix_task_label_assignments_label_id", "task_label_assignments", ["label_id"])

    # Project teams
    op.create_table(
        "project_teams",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.Uuid(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "team_id", name="uq_project_team_pair"),
    )
    op.create_index("ix_project_teams_organization_id", "project_teams", ["organization_id"])
    op.create_index("ix_project_teams_project_id", "project_teams", ["project_id"])
    op.create_index("ix_project_teams_team_id", "project_teams", ["team_id"])

    # Invitations
    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("invited_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_invitations_organization_id", "invitations", ["organization_id"])
    op.create_index("ix_invitations_email", "invitations", ["email"])
    op.create_index("ix_invitations_token_hash", "invitations", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_table("invitations")
    op.drop_table("project_teams")
    op.drop_table("task_label_assignments")
    op.drop_column("task_labels", "description")
    op.drop_column("task_checklists", "completed_at")
    op.drop_column("task_checklists", "assignee_id")
    op.drop_index("ix_tasks_team_id", table_name="tasks")
    op.drop_column("tasks", "team_id")
    op.drop_column("tasks", "version")
    op.drop_column("tasks", "position")
