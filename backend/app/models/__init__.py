"""Export all SQLAlchemy models so Alembic metadata includes every table."""

from app.core.database import Base
from app.models.audit import ActivityLog
from app.models.notification import NotificationEvent, TaskReminder
from app.models.organization import Membership, Organization
from app.models.project import Project, ProjectMember
from app.models.task import (
    Task,
    TaskAssignee,
    TaskAttachment,
    TaskChecklist,
    TaskComment,
    TaskDependency,
    TaskLabel,
)
from app.models.team import Team, TeamMember
from app.models.user import User

__all__ = [
    "Base",
    "User",
    "Organization",
    "Membership",
    "Team",
    "TeamMember",
    "Project",
    "ProjectMember",
    "Task",
    "TaskAssignee",
    "TaskChecklist",
    "TaskDependency",
    "TaskComment",
    "TaskAttachment",
    "TaskLabel",
    "TaskReminder",
    "NotificationEvent",
    "ActivityLog",
]

