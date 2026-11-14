"""Pure domain enums and value types for PULSE."""

from enum import StrEnum


class TaskStatus(StrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    IN_REVIEW = "IN_REVIEW"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class TaskPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class DeadlineState(StrEnum):
    """Temporal state of a task — independent of workflow TaskStatus."""

    NO_DUE_DATE = "NO_DUE_DATE"
    NORMAL = "NORMAL"
    ATTENTION = "ATTENTION"
    UPCOMING = "UPCOMING"
    TOMORROW = "TOMORROW"
    TODAY = "TODAY"
    OVERDUE = "OVERDUE"
    COMPLETED = "COMPLETED"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class MembershipRole(StrEnum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"
    VIEWER = "VIEWER"


class NotificationChannel(StrEnum):
    IN_APP = "IN_APP"
    WHATSAPP = "WHATSAPP"
    EMAIL = "EMAIL"


class NotificationStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

