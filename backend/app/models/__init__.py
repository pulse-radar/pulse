"""Export all SQLAlchemy models so Alembic metadata includes every table."""

from app.core.database import Base
from app.models.app_error import AppError
from app.models.audit import ActivityLog
from app.models.capture import CaptureChannel, CaptureConnection, CaptureEvent
from app.models.imports import ImportItem, ImportJob
from app.models.invitation import Invitation
from app.models.notification import (
    Notification,
    NotificationDelivery,
    NotificationEvent,
    NotificationPreference,
    OutboxEvent,
    TaskReminder,
)
from app.models.organization import Membership, Organization
from app.models.project import Project, ProjectMember, ProjectTeam
from app.models.project_template import ProjectTemplate
from app.models.push import PushSubscription, SystemSetting
from app.models.task import (
    Task,
    TaskAssignee,
    TaskAttachment,
    TaskChecklist,
    TaskComment,
    TaskDependency,
    TaskLabel,
    TaskLabelAssignment,
)
from app.models.team import Team, TeamMember
from app.models.user import MfaChallenge, PasswordResetToken, User, WhatsAppVerification
from app.models.weekly_report import WeeklyReportSettings
from app.models.whatsapp import WhatsAppGroupLink, WhatsAppInboundMessage

__all__ = [
    "Base",
    "CaptureChannel",
    "CaptureConnection",
    "CaptureEvent",
    "MfaChallenge",
    "PushSubscription",
    "SystemSetting",
    "AppError",
    "User",
    "PasswordResetToken",
    "WhatsAppVerification",
    "WeeklyReportSettings",
    "WhatsAppGroupLink",
    "WhatsAppInboundMessage",
    "Organization",
    "Membership",
    "Team",
    "TeamMember",
    "Project",
    "ProjectMember",
    "ProjectTeam",
    "ProjectTemplate",
    "Task",
    "TaskAssignee",
    "TaskChecklist",
    "TaskDependency",
    "TaskComment",
    "TaskAttachment",
    "TaskLabel",
    "TaskLabelAssignment",
    "Invitation",
    "TaskReminder",
    "Notification",
    "NotificationPreference",
    "NotificationDelivery",
    "NotificationEvent",
    "OutboxEvent",
    "ActivityLog",
    "ImportJob",
    "ImportItem",
]

