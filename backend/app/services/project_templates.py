"""Project templates: ready-made and workspace-defined; create projects with tasks from them."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PulseError
from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import TaskPriority, TaskStatus
from app.domain.project_templates import BUILTIN_TEMPLATES
from app.domain.recurrence import InvalidRecurrence, normalize_rule
from app.models.organization import Organization
from app.models.project import Project
from app.models.project_template import ProjectTemplate
from app.models.task import Task, TaskChecklist
from app.schemas.project import ProjectCreate
from app.schemas.task import ChecklistItemCreate, TaskCreate

MAX_ITEMS = 100
BUILTIN_PREFIX = "builtin:"


class TemplateItem(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    offset_days: int = Field(default=0, ge=0, le=730)
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] = "MEDIUM"
    recurrence: str | None = None
    checklist: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("recurrence")
    @classmethod
    def _rule(cls, v: str | None) -> str | None:
        try:
            return normalize_rule(v)
        except InvalidRecurrence as exc:
            raise ValueError(str(exc)) from exc


class TemplateOut(BaseModel):
    id: str  # "builtin:<key>" or the UUID of a workspace template
    name: str
    description: str | None = None
    color: str
    builtin: bool
    duration_days: int
    items: list[TemplateItem]


class InstantiateRequest(BaseModel):
    template_id: str = Field(min_length=3, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    start_date: date
    assignee_id: UUID | None = None
    team_ids: list[UUID] = Field(default_factory=list)


class SaveAsTemplateRequest(BaseModel):
    project_id: UUID
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


def _out(*, id_: str, name: str, description, color: str, builtin: bool, items: list) -> TemplateOut:
    parsed = [TemplateItem(**i) for i in items]
    return TemplateOut(
        id=id_,
        name=name,
        description=description,
        color=color,
        builtin=builtin,
        duration_days=max((i.offset_days for i in parsed), default=0),
        items=parsed,
    )


class ProjectTemplateService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id

    async def list(self) -> list[TemplateOut]:
        builtins = [
            _out(id_=BUILTIN_PREFIX + t["key"], name=t["name"], description=t["description"], color=t["color"], builtin=True, items=t["items"])
            for t in BUILTIN_TEMPLATES
        ]
        rows = (
            await self.session.execute(
                select(ProjectTemplate)
                .where(ProjectTemplate.organization_id == self.organization_id)
                .order_by(ProjectTemplate.created_at.desc())
            )
        ).scalars()
        own = [
            _out(id_=str(r.id), name=r.name, description=r.description, color=r.color, builtin=False, items=r.items or [])
            for r in rows
        ]
        return own + builtins

    async def get(self, template_id: str) -> TemplateOut:
        if template_id.startswith(BUILTIN_PREFIX):
            key = template_id[len(BUILTIN_PREFIX):]
            for t in BUILTIN_TEMPLATES:
                if t["key"] == key:
                    return _out(id_=template_id, name=t["name"], description=t["description"], color=t["color"], builtin=True, items=t["items"])
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.")
        try:
            uid = UUID(template_id)
        except ValueError as exc:
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.") from exc
        row = await self.session.scalar(
            select(ProjectTemplate).where(ProjectTemplate.id == uid, ProjectTemplate.organization_id == self.organization_id)
        )
        if row is None:
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.")
        return _out(id_=str(row.id), name=row.name, description=row.description, color=row.color, builtin=False, items=row.items or [])

    async def _timezone(self):
        name = await self.session.scalar(
            select(Organization.default_timezone).where(Organization.id == self.organization_id)
        )
        return resolve_zoneinfo(name or "America/Sao_Paulo")

    async def instantiate(self, payload: InstantiateRequest, actor_id: UUID) -> UUID:
        from app.services.project import ProjectService
        from app.services.task import TaskService

        template = await self.get(payload.template_id)
        tz = await self._timezone()
        start = datetime.combine(payload.start_date, time(9, 0), tzinfo=tz)
        end = datetime.combine(payload.start_date + timedelta(days=template.duration_days), time(18, 0), tzinfo=tz)
        project = await ProjectService(self.session, self.organization_id).create_project(
            ProjectCreate(
                name=payload.name,
                description=template.description,
                color=template.color,
                start_at=start.astimezone(UTC),
                due_at=end.astimezone(UTC),
                team_ids=payload.team_ids,
            ),
            actor_id,
        )
        tasks = TaskService(self.session, self.organization_id, timezone_name=str(tz))
        for item in template.items:
            due_local = datetime.combine(payload.start_date + timedelta(days=item.offset_days), time(12, 0), tzinfo=tz)
            created = await tasks.create_task(
                TaskCreate(
                    title=item.title,
                    description=item.description,
                    project_id=project.id,
                    status=TaskStatus.TODO,
                    priority=TaskPriority(item.priority),
                    due_at=due_local.astimezone(UTC),
                    due_has_time=False,
                    assignee_id=payload.assignee_id,
                    recurrence=item.recurrence,
                ),
                actor_id,
            )
            for title in item.checklist:
                if title.strip():
                    await tasks.add_checklist_item(created.id, ChecklistItemCreate(title=title.strip()[:255]), actor_id)
        return project.id

    async def save_from_project(self, payload: SaveAsTemplateRequest, actor_id: UUID) -> TemplateOut:
        project = await self.session.scalar(
            select(Project).where(Project.id == payload.project_id, Project.organization_id == self.organization_id)
        )
        if project is None:
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Projeto não encontrado.")
        tasks = list(
            (
                await self.session.execute(
                    select(Task)
                    .where(
                        Task.organization_id == self.organization_id,
                        Task.project_id == project.id,
                        Task.status != TaskStatus.CANCELLED.value,
                    )
                    .order_by(Task.due_at.asc().nulls_last(), Task.created_at.asc())
                    .limit(MAX_ITEMS)
                )
            ).scalars()
        )
        if not tasks:
            raise PulseError(code="TEMPLATE_EMPTY", message="O projeto não tem tarefas para virar modelo.", status_code=422)
        tz = await self._timezone()

        def local_date(dt: datetime | None) -> date | None:
            if dt is None:
                return None
            return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).astimezone(tz).date()

        dates = [d for d in (local_date(t.due_at) for t in tasks) if d is not None]
        base = local_date(project.start_at) or (min(dates) if dates else None)
        checklists: dict[UUID, list[str]] = {}
        rows = await self.session.execute(
            select(TaskChecklist.task_id, TaskChecklist.title)
            .where(TaskChecklist.task_id.in_([t.id for t in tasks]))
            .order_by(TaskChecklist.position.asc())
        )
        for task_id, title in rows.all():
            checklists.setdefault(task_id, []).append(title)

        items = []
        for t in tasks:
            due = local_date(t.due_at)
            offset = max(0, (due - base).days) if (due and base) else 0
            items.append(
                TemplateItem(
                    title=t.title,
                    description=t.description,
                    offset_days=min(offset, 730),
                    priority=t.priority,
                    recurrence=t.recurrence,
                    checklist=checklists.get(t.id, [])[:50],
                ).model_dump()
            )
        row = ProjectTemplate(
            organization_id=self.organization_id,
            name=(payload.name or project.name).strip(),
            description=payload.description if payload.description is not None else project.description,
            color=project.color,
            items=items,
            created_by=actor_id,
        )
        self.session.add(row)
        await self.session.flush()
        return _out(id_=str(row.id), name=row.name, description=row.description, color=row.color, builtin=False, items=items)

    async def delete(self, template_id: str) -> None:
        if template_id.startswith(BUILTIN_PREFIX):
            raise PulseError(code="TEMPLATE_BUILTIN", message="Os modelos prontos não podem ser excluídos.", status_code=422)
        try:
            uid = UUID(template_id)
        except ValueError as exc:
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.") from exc
        row = await self.session.scalar(
            select(ProjectTemplate).where(ProjectTemplate.id == uid, ProjectTemplate.organization_id == self.organization_id)
        )
        if row is None:
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.")
        await self.session.delete(row)
        await self.session.flush()
