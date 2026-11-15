from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.enums import (
    DuplicateDecision,
    FieldSource,
    ImportItemResult,
    ImportSourceType,
    ImportStatus,
    TaskPriority,
    TaskStatus,
)

DateFormatLiteral = Literal["DMY", "MDY", "YMD"]


class ImportItemData(BaseModel):
    """Editable fields of a preview item. Validated again at confirmation time."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    project_id: UUID | None = None
    assignee_id: UUID | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.TODO
    start_date: date | None = None
    start_time: time | None = None
    due_date: date | None = None
    due_time: time | None = None
    checklist: list[str] = Field(default_factory=list, max_length=50)
    label_ids: list[UUID] = Field(default_factory=list, max_length=20)
    depends_on: list[int] = Field(default_factory=list, max_length=20)

    @field_validator("checklist")
    @classmethod
    def _clean_checklist(cls, items: list[str]) -> list[str]:
        cleaned = [i.strip()[:255] for i in items if i and i.strip()]
        return cleaned


class FieldProvenance(BaseModel):
    source: FieldSource
    evidence: str | None = None
    note: str | None = None
    alternatives: list[date] = Field(default_factory=list)


class ImportWarning(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"]
    field: str | None = None
    message: str


class MemberCandidate(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    match: Literal["EXACT", "PARTIAL"]


class ProjectCandidate(BaseModel):
    id: UUID
    name: str
    match: Literal["EXACT", "PARTIAL"]


class DependencyCandidate(BaseModel):
    position: int
    title: str


class DuplicateCandidate(BaseModel):
    task_id: UUID | None = None
    position: int | None = None  # duplicate inside the same import batch
    title: str
    due_at: datetime | None = None
    project_name: str | None = None
    score: float
    reasons: list[str] = Field(default_factory=list)


class ImportMentions(BaseModel):
    assignee_mention: str | None = None
    participant_mentions: list[str] = Field(default_factory=list)
    project_mention: str | None = None
    label_suggestions: list[str] = Field(default_factory=list)
    dependency_mentions: list[str] = Field(default_factory=list)
    assignee_candidates: list[MemberCandidate] = Field(default_factory=list)
    project_candidates: list[ProjectCandidate] = Field(default_factory=list)
    dependency_candidates: list[DependencyCandidate] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    field_issues: list[dict] = Field(default_factory=list)


class ImportItemResponse(BaseModel):
    id: UUID
    position: int
    selected: bool
    data: ImportItemData
    provenance: dict[str, FieldProvenance]
    mentions: ImportMentions
    warnings: list[ImportWarning]
    duplicates: list[DuplicateCandidate]
    duplicate_decision: DuplicateDecision | None = None
    source_ref: str | None = None
    raw_excerpt: str | None = None
    result_status: ImportItemResult
    created_task_id: UUID | None = None
    result_error: str | None = None


class ImportSummary(BaseModel):
    total: int
    selected: int
    complete: int
    with_warnings: int
    with_errors: int
    can_confirm: bool


class ImportItemsResponse(BaseModel):
    items: list[ImportItemResponse]
    summary: ImportSummary


class SheetPreviewResponse(BaseModel):
    name: str
    row_count: int
    header_row: int
    headers: list[str]
    sample_rows: list[list[str]]
    top_rows: list[list[str]] = Field(default_factory=list)
    suggested_mapping: dict[str, str | None]


class ImportJobResponse(BaseModel):
    id: UUID
    source_type: ImportSourceType
    status: ImportStatus
    original_filename: str | None = None
    file_size_bytes: int | None = None
    default_project_id: UUID | None = None
    reference_date: date
    timezone: str
    interpreter: str | None = None
    uses_external_ai: bool = False
    sheets: list[SheetPreviewResponse] = Field(default_factory=list)
    encoding: str | None = None
    delimiter: str | None = None
    page_count: int | None = None
    options: dict | None = None
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    attempts: int = 0
    result: dict | None = None
    reused: bool = False
    created_at: datetime
    updated_at: datetime
    analyzed_at: datetime | None = None
    completed_at: datetime | None = None


class ImportJobListResponse(BaseModel):
    items: list[ImportJobResponse]


class ImportTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    default_project_id: UUID | None = None
    reference_date: date | None = None


class ImportAnalyzeRequest(BaseModel):
    sheet_name: str | None = Field(default=None, max_length=120)
    header_row: int | None = Field(default=None, ge=1, le=50)
    column_mapping: dict[str, str | None] = Field(default_factory=dict)
    header_overrides: dict[str, str] = Field(default_factory=dict)
    delimiter: Literal[",", ";", "\t", "|"] | None = None
    date_format: DateFormatLiteral = "DMY"
    default_project_id: UUID | None = None
    clear_default_project: bool = False
    reference_date: date | None = None


class ImportItemUpdate(BaseModel):
    data: ImportItemData | None = None
    selected: bool | None = None
    duplicate_decision: DuplicateDecision | None = None
    clear_duplicate_decision: bool = False
    # Fields whose current value the user explicitly confirms (e.g. an ambiguous date)
    confirm_fields: list[str] = Field(default_factory=list, max_length=20)


class ImportBulkUpdate(BaseModel):
    action: Literal[
        "select_all",
        "deselect_all",
        "select_valid",
        "confirm_exact_assignees",
        "confirm_exact_projects",
        "set_project",
    ]
    project_id: UUID | None = None


class ImportConfirmRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_\-:.]+$")


class ImportConfirmItemResult(BaseModel):
    item_id: UUID
    position: int
    title: str | None
    result_status: ImportItemResult
    created_task_id: UUID | None = None
    error: str | None = None


class ImportConfirmResponse(BaseModel):
    job_id: UUID
    status: ImportStatus
    created: int
    skipped: int
    failed: int
    dependencies_created: int
    dependencies_failed: int
    items: list[ImportConfirmItemResult]
    replayed: bool = False


class ImportCapabilitiesResponse(BaseModel):
    formats: list[dict]
    max_file_mb: float
    max_text_chars: int
    max_rows: int
    max_items: int
    max_pdf_pages: int
    interpreter: str
    uses_external_ai: bool
    ai_provider: str | None = None
    ai_model: str | None = None
    pulse_fields: list[dict]
    retention: dict
