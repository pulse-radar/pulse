from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.deadline import is_valid_timezone
from app.schemas.project import ProjectResponse
from app.schemas.task import TaskResponse


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    user_id: UUID
    type: str
    title: str
    message: str
    entity_type: str | None = None
    entity_id: UUID | None = None
    is_read: bool
    read_at: datetime | None = None
    metadata_json: dict | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    limit: int
    offset: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class NotificationPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    user_id: UUID
    timezone: str
    preferred_hour: int
    preferred_minute: int
    offsets_days: list[int]
    notify_assigned: bool
    notify_participating: bool
    notify_project_watched: bool
    in_app_enabled: bool
    whatsapp_enabled: bool
    email_enabled: bool
    digest_daily_enabled: bool
    digest_weekly_enabled: bool


class NotificationPreferenceUpdate(BaseModel):
    timezone: str | None = Field(default=None, max_length=64)
    preferred_hour: int | None = Field(default=None, ge=0, le=23)
    preferred_minute: int | None = Field(default=None, ge=0, le=59)
    offsets_days: list[int] | None = None
    notify_assigned: bool | None = None
    notify_participating: bool | None = None
    notify_project_watched: bool | None = None
    in_app_enabled: bool | None = None
    whatsapp_enabled: bool | None = None
    digest_daily_enabled: bool | None = None
    digest_weekly_enabled: bool | None = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str | None) -> str | None:
        if v is not None and not is_valid_timezone(v):
            raise ValueError("Invalid IANA timezone identifier.")
        return v

    @field_validator("offsets_days")
    @classmethod
    def validate_offsets(cls, v: list[int] | None) -> list[int] | None:
        if v is None:
            return None
        for d in v:
            if d < -30 or d > 60:
                raise ValueError("Reminder offsets must be between -30 and 60 days.")
        return sorted(set(v), reverse=True)


class OperationalDigestResponse(BaseModel):
    period: str  # "daily" | "weekly"
    timezone: str
    generated_at: datetime
    due_today: list[TaskResponse]
    overdue: list[TaskResponse]
    upcoming: list[TaskResponse]
    critical_risk: list[TaskResponse]
    projects_at_risk: list[ProjectResponse]


class WorkerStatusResponse(BaseModel):
    pending_reminders: int
    failed_reminders: int
    sent_reminders: int
    pending_outbox: int
    failed_outbox: int
    pending_deliveries: int
    failed_deliveries: int

