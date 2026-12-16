"""Pure domain enums and value types for PULSE."""

from enum import StrEnum


class TaskStatus(StrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    IN_REVIEW = "IN_REVIEW"
    BLOCKED = "BLOCKED"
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
    PUSH = "PUSH"


class NotificationStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class NotificationType(StrEnum):
    REMINDER_UPCOMING = "REMINDER_UPCOMING"
    REMINDER_TODAY = "REMINDER_TODAY"
    REMINDER_OVERDUE = "REMINDER_OVERDUE"
    TASK_ASSIGNED = "TASK_ASSIGNED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_BLOCKED = "TASK_BLOCKED"
    DEADLINE_CHANGED = "DEADLINE_CHANGED"
    ASSIGNEE_CHANGED = "ASSIGNEE_CHANGED"
    COMMENT_ADDED = "COMMENT_ADDED"
    INVITE_RECEIVED = "INVITE_RECEIVED"
    PROJECT_UPDATED = "PROJECT_UPDATED"
    CAPTURE_REVIEW = "CAPTURE_REVIEW"


class OutboxStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"



class ImportSourceType(StrEnum):
    XLSX = "XLSX"
    CSV = "CSV"
    PDF = "PDF"
    TEXT = "TEXT"
    # Automatic capture (app.services.capture): text that arrived by itself
    GMAIL = "GMAIL"
    DRIVE = "DRIVE"
    MEETING = "MEETING"


class ImportStatus(StrEnum):
    """Lifecycle of an import job. Tasks are only ever created in IMPORTING."""

    UPLOADED = "UPLOADED"  # file stored, waiting for structural inspection (tabular)
    CONFIGURATION_REQUIRED = "CONFIGURATION_REQUIRED"  # tabular: user must pick sheet/mapping
    PROCESSING = "PROCESSING"  # extraction + interpretation queued/running in the worker
    REVIEW_REQUIRED = "REVIEW_REQUIRED"  # preview ready; some selected items have blocking issues
    READY_TO_IMPORT = "READY_TO_IMPORT"  # preview ready; every selected item is valid
    IMPORTING = "IMPORTING"  # confirmation in progress
    COMPLETED = "COMPLETED"  # every selected item was created
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS"  # partial: some items failed
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ACTIVE_IMPORT_STATUSES = frozenset(
    {
        ImportStatus.UPLOADED,
        ImportStatus.CONFIGURATION_REQUIRED,
        ImportStatus.PROCESSING,
        ImportStatus.REVIEW_REQUIRED,
        ImportStatus.READY_TO_IMPORT,
        ImportStatus.IMPORTING,
    }
)

TERMINAL_IMPORT_STATUSES = frozenset(
    {
        ImportStatus.COMPLETED,
        ImportStatus.COMPLETED_WITH_ERRORS,
        ImportStatus.FAILED,
        ImportStatus.CANCELLED,
    }
)


class FieldSource(StrEnum):
    """Provenance of every value shown in the import preview."""

    EXTRACTED = "EXTRACTED"  # literally present in the source
    INFERRED = "INFERRED"  # derived deterministically (e.g. "amanhã" + reference date)
    SUGGESTED = "SUGGESTED"  # a suggestion (e.g. "urgente" -> priority URGENT); not a fact
    AMBIGUOUS = "AMBIGUOUS"  # more than one plausible reading; must be confirmed
    MISSING = "MISSING"  # not present in the source
    USER = "USER"  # set or confirmed by the user in the preview


class ImportItemResult(StrEnum):
    PENDING = "PENDING"
    CREATED = "CREATED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"


class DuplicateDecision(StrEnum):
    IMPORT_ANYWAY = "IMPORT_ANYWAY"
    DISCARD = "DISCARD"
