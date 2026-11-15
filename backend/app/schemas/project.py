from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    color: str = Field(default="#6366F1", pattern=r"^#[0-9A-Fa-f]{6}$")
    status: str = Field(default="ACTIVE", max_length=32)
    start_at: datetime | None = None
    due_at: datetime | None = None
    team_ids: list[UUID] = Field(default_factory=list)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    status: str | None = Field(default=None, max_length=32)
    start_at: datetime | None = None
    due_at: datetime | None = None
    team_ids: list[UUID] | None = None


class ProjectTeamSummary(BaseModel):
    id: UUID
    name: str


class ProjectIndicators(BaseModel):
    total_tasks: int
    completed_tasks: int
    open_tasks: int
    overdue_tasks: int
    at_risk_tasks: int
    progress_percent: int


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    description: str | None = None
    status: str
    color: str
    start_at: datetime | None = None
    due_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime
    updated_at: datetime
    indicators: ProjectIndicators | None = None
    teams: list[ProjectTeamSummary] = Field(default_factory=list)


class ProjectListResponse(BaseModel):
    items: list[ProjectResponse]
    total: int
    limit: int
    offset: int
