from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.domain.enums import TaskStatus
from app.schemas.task import TaskResponse


class DashboardCounts(BaseModel):
    today: int
    overdue: int
    tomorrow: int
    next_7_days: int
    at_risk: int
    total_open: int
    completed_total: int
    in_progress: int = 0
    blocked: int = 0
    completed_today: int = 0


class StatusDistributionItem(BaseModel):
    status: TaskStatus
    count: int


class ProjectHealthSummary(BaseModel):
    id: UUID
    name: str
    color: str
    status: str
    due_at: datetime | None = None
    open_tasks: int
    overdue_tasks: int


class ActivityItem(BaseModel):
    id: UUID
    entity_type: str
    entity_id: UUID
    action: str
    actor_name: str | None = None
    metadata_json: dict | None = None
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    counts: DashboardCounts
    overdue_tasks: list[TaskResponse]
    today_tasks: list[TaskResponse]
    upcoming_tasks: list[TaskResponse]
    priority_tasks: list[TaskResponse]
    status_distribution: list[StatusDistributionItem]
    projects_summary: list[ProjectHealthSummary]
    recent_activities: list[ActivityItem]

