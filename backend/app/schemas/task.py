from datetime import UTC, date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.enums import DeadlineState, RiskLevel, TaskPriority, TaskStatus
from app.schemas.label import LabelResponse


def _to_utc(v: datetime | None) -> datetime | None:
    """Store instants in UTC (some drivers drop the offset of aware datetimes)."""
    if v is not None and v.tzinfo is not None:
        return v.astimezone(UTC)
    return v


def _check_recurrence(v: str | None) -> str | None:
    from app.domain.recurrence import InvalidRecurrence, normalize_rule

    try:
        return normalize_rule(v)
    except InvalidRecurrence as exc:
        raise ValueError(str(exc)) from exc


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    project_id: UUID | None = None
    team_id: UUID | None = None
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    start_at: datetime | None = None
    due_at: datetime | None = None
    due_has_time: bool = True
    assignee_id: UUID | None = None
    participant_ids: list[UUID] = Field(default_factory=list)
    label_ids: list[UUID] = Field(default_factory=list)
    # DAILY | WEEKDAYS | WEEKLY:0,2 | MONTHLY:5  (see app.domain.recurrence)
    recurrence: str | None = Field(default=None, max_length=40)
    requires_approval: bool = False

    @field_validator("due_at", "start_at")
    @classmethod
    def _utc_instants(cls, v: datetime | None) -> datetime | None:
        return _to_utc(v)

    @field_validator("recurrence")
    @classmethod
    def _valid_recurrence(cls, v: str | None) -> str | None:
        return _check_recurrence(v)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    project_id: UUID | None = None
    team_id: UUID | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    due_has_time: bool | None = None
    assignee_id: UUID | None = None
    clear_start_at: bool = False
    clear_due_at: bool = False
    clear_project: bool = False
    clear_team: bool = False
    clear_assignee: bool = False
    recurrence: str | None = Field(default=None, max_length=40)
    clear_recurrence: bool = False
    requires_approval: bool | None = None
    expected_version: int | None = None
    override_blocked: bool = False

    @field_validator("due_at", "start_at")
    @classmethod
    def _utc_instants(cls, v: datetime | None) -> datetime | None:
        return _to_utc(v)

    @field_validator("recurrence")
    @classmethod
    def _valid_recurrence(cls, v: str | None) -> str | None:
        return _check_recurrence(v)


class TaskMoveRequest(BaseModel):
    status: TaskStatus
    position: int = Field(ge=0)
    expected_version: int | None = None
    override_blocked: bool = False


class TaskProjectSummary(BaseModel):
    id: UUID
    name: str
    color: str


class TaskAssigneeSummary(BaseModel):
    id: UUID
    full_name: str
    email: str


class TaskParticipantSummary(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    role: str


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID | None = None
    team_id: UUID | None = None
    title: str
    description: str | None = None
    status: TaskStatus
    priority: TaskPriority
    position: int
    version: int
    start_at: datetime | None = None
    due_at: datetime | None = None
    due_has_time: bool = True
    completed_at: datetime | None = None
    created_by: UUID | None = None
    recurrence: str | None = None
    recurrence_label: str | None = None
    requires_approval: bool = False
    approval_status: str | None = None
    approval_note: str | None = None
    approval_requested_by: UUID | None = None
    approval_requested_at: datetime | None = None
    approval_decided_by: UUID | None = None
    approval_decided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    # Computed domain fields
    deadline_state: DeadlineState
    seconds_remaining: int | None = None
    overdue_seconds: int | None = None
    days_until_due: int | None = None
    risk_score: int
    risk_level: RiskLevel
    risk_factors: list[str]
    risk_reasons: list[str] = Field(default_factory=list)

    # Enriched relations
    project: TaskProjectSummary | None = None
    assignee: TaskAssigneeSummary | None = None
    participants: list[TaskParticipantSummary] = Field(default_factory=list)
    labels: list[LabelResponse] = Field(default_factory=list)
    checklist_total: int = 0
    checklist_completed: int = 0
    # Derived, never stored: completed / total checklist items (None when there is no checklist).
    progress_percent: int | None = None
    blocked_by_count: int = 0
    blocking_count: int = 0
    is_blocked_by_dependencies: bool = False


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    limit: int
    offset: int


class ChecklistItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    assignee_id: UUID | None = None
    due_date: date | None = None
    is_required: bool = False


class ChecklistItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    is_completed: bool | None = None
    assignee_id: UUID | None = None
    clear_assignee: bool = False
    due_date: date | None = None
    clear_due_date: bool = False
    is_required: bool | None = None


class ChecklistReorderRequest(BaseModel):
    item_ids: list[UUID] = Field(min_length=1)


class ChecklistItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    title: str
    is_completed: bool
    position: int
    assignee_id: UUID | None = None
    completed_at: datetime | None = None
    due_date: date | None = None
    is_required: bool = False
    created_at: datetime


class TaskDependencyCreate(BaseModel):
    depends_on_task_id: UUID


class TaskDependencyNode(BaseModel):
    dependency_id: UUID
    task_id: UUID
    title: str
    status: TaskStatus
    deadline_state: DeadlineState
    is_resolved: bool


class TaskDependenciesResponse(BaseModel):
    blocked_by: list[TaskDependencyNode]
    blocking: list[TaskDependencyNode]


class TaskCommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


class TaskCommentUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


class TaskCommentResponse(BaseModel):
    id: UUID
    task_id: UUID
    author_id: UUID | None = None
    author_name: str | None = None
    content: str
    created_at: datetime
    updated_at: datetime


class TaskActivityResponse(BaseModel):
    id: UUID
    entity_type: str
    entity_id: UUID
    action: str
    actor_id: UUID | None = None
    actor_name: str | None = None
    metadata_json: dict | None = None
    created_at: datetime


class TaskParticipantsUpdate(BaseModel):
    participant_ids: list[UUID]


class ApprovalDecision(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=1000)
