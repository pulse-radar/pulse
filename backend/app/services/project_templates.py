"""Templates: projects (several tasks) and tasks (one task), ready-made or workspace-defined.

Using a template always creates NEW projects/tasks/checklist items (never reuses ids).
Workspace templates can be edited, duplicated and archived (archive instead of delete).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PulseError
from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import TaskPriority, TaskStatus
from app.domain.project_templates import BUILTIN_TASK_TEMPLATES, BUILTIN_TEMPLATES
from app.domain.recurrence import InvalidRecurrence, normalize_rule
from app.models.audit import ActivityLog
from app.models.organization import Organization
from app.models.project import Project
from app.models.project_template import ProjectTemplate
from app.models.task import Task, TaskChecklist, TaskLabel, TaskLabelAssignment
from app.repositories.audit import ActivityLogRepository
from app.schemas.project import ProjectCreate
from app.schemas.task import ChecklistItemCreate, TaskCreate

MAX_ITEMS = 100
BUILTIN_PREFIX = "builtin:"
Kind = Literal["PROJECT", "TASK"]


class TemplateItem(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    offset_days: int = Field(default=0, ge=0, le=730)
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] = "MEDIUM"
    recurrence: str | None = None
    checklist: list[str] = Field(default_factory=list, max_length=50)
    # Checklist titles (subset of `checklist`) that must be done before completing the task.
    required_checklist: list[str] = Field(default_factory=list, max_length=50)
    # Label names; matched to the workspace labels when the template is used.
    labels: list[str] = Field(default_factory=list, max_length=10)
    requires_approval: bool = False

    @field_validator("recurrence")
    @classmethod
    def _rule(cls, v: str | None) -> str | None:
        try:
            return normalize_rule(v)
        except InvalidRecurrence as exc:
            raise ValueError(str(exc)) from exc


class TemplateOut(BaseModel):
    id: str  # "builtin:<key>" or the UUID of a workspace template
    kind: Kind = "PROJECT"
    name: str
    description: str | None = None
    color: str
    builtin: bool
    archived: bool = False
    duration_days: int
    items: list[TemplateItem]


class InstantiateRequest(BaseModel):
    template_id: str = Field(min_length=3, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    start_date: date
    assignee_id: UUID | None = None
    team_ids: list[UUID] = Field(default_factory=list)
    request_id: str | None = Field(default=None, max_length=64)  # idempotency key from the client


class InstantiateTaskRequest(BaseModel):
    template_id: str = Field(min_length=3, max_length=80)
    project_id: UUID | None = None
    assignee_id: UUID | None = None
    start_date: date | None = None  # default: today
    title: str | None = Field(default=None, min_length=2, max_length=255)
    request_id: str | None = Field(default=None, max_length=64)


class SaveAsTemplateRequest(BaseModel):
    project_id: UUID
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class SaveTaskAsTemplateRequest(BaseModel):
    task_id: UUID
    name: str | None = Field(default=None, min_length=2, max_length=160)


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    items: list[TemplateItem] | None = Field(default=None, min_length=1, max_length=MAX_ITEMS)


def _out(*, id_: str, kind: str, name: str, description, color: str, builtin: bool, items: list, archived: bool = False) -> TemplateOut:
    parsed = [TemplateItem(**i) for i in items]
    return TemplateOut(
        id=id_,
        kind=kind,  # type: ignore[arg-type]
        name=name,
        description=description,
        color=color,
        builtin=builtin,
        archived=archived,
        duration_days=max((i.offset_days for i in parsed), default=0),
        items=parsed,
    )


def _row_out(row: ProjectTemplate) -> TemplateOut:
    return _out(
        id_=str(row.id),
        kind=row.kind,
        name=row.name,
        description=row.description,
        color=row.color,
        builtin=False,
        items=row.items or [],
        archived=row.archived_at is not None,
    )


def _builtins(kind: str) -> list[dict]:
    return BUILTIN_TEMPLATES if kind == "PROJECT" else BUILTIN_TASK_TEMPLATES


class ProjectTemplateService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id
        self.audit = ActivityLogRepository(session, organization_id)

    # ------------------------------------------------------------------ read
    async def list(self, kind: Kind = "PROJECT", include_archived: bool = False) -> list[TemplateOut]:
        q = select(ProjectTemplate).where(
            ProjectTemplate.organization_id == self.organization_id, ProjectTemplate.kind == kind
        )
        if not include_archived:
            q = q.where(ProjectTemplate.archived_at.is_(None))
        own = [_row_out(r) for r in (await self.session.execute(q.order_by(ProjectTemplate.created_at.desc()))).scalars()]
        builtins = [
            _out(id_=BUILTIN_PREFIX + t["key"], kind=kind, name=t["name"], description=t["description"], color=t["color"], builtin=True, items=t["items"])
            for t in _builtins(kind)
        ]
        return own + builtins

    async def _row(self, template_id: str) -> ProjectTemplate:
        try:
            uid = UUID(template_id)
        except ValueError as exc:
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.") from exc
        row = await self.session.scalar(
            select(ProjectTemplate).where(ProjectTemplate.id == uid, ProjectTemplate.organization_id == self.organization_id)
        )
        if row is None:
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.")
        return row

    async def get(self, template_id: str) -> TemplateOut:
        if template_id.startswith(BUILTIN_PREFIX):
            key = template_id[len(BUILTIN_PREFIX):]
            for kind in ("PROJECT", "TASK"):
                for t in _builtins(kind):
                    if t["key"] == key:
                        return _out(id_=template_id, kind=kind, name=t["name"], description=t["description"], color=t["color"], builtin=True, items=t["items"])
            raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Modelo não encontrado.")
        return _row_out(await self._row(template_id))

    async def _timezone(self):
        name = await self.session.scalar(select(Organization.default_timezone).where(Organization.id == self.organization_id))
        return resolve_zoneinfo(name or "America/Sao_Paulo")

    async def _already_done(self, action: str, request_id: str | None, actor_id: UUID) -> UUID | None:
        """Idempotency: the same request_id from the same person returns the first result."""
        if not request_id:
            return None
        rows = (
            await self.session.execute(
                select(ActivityLog.entity_id, ActivityLog.metadata_json)
                .where(
                    ActivityLog.organization_id == self.organization_id,
                    ActivityLog.actor_id == actor_id,
                    ActivityLog.action == action,
                )
                .order_by(ActivityLog.created_at.desc())
                .limit(50)
            )
        ).all()
        for entity_id, meta in rows:
            if (meta or {}).get("request_id") == request_id:
                return entity_id
        return None

    # ------------------------------------------------------------- create from
    async def _labels_by_name(self, names: set[str]) -> dict[str, UUID]:
        if not names:
            return {}
        rows = await self.session.execute(
            select(TaskLabel.name, TaskLabel.id).where(TaskLabel.organization_id == self.organization_id)
        )
        wanted = {n.strip().lower() for n in names}
        return {name.lower(): lid for name, lid in rows.all() if name.lower() in wanted}

    async def _create_task(self, tasks, item: TemplateItem, *, project_id, assignee_id, start: date, tz, labels: dict, actor_id, title=None):
        due_local = datetime.combine(start + timedelta(days=item.offset_days), time(12, 0), tzinfo=tz)
        created = await tasks.create_task(
            TaskCreate(
                title=title or item.title,
                description=item.description,
                project_id=project_id,
                status=TaskStatus.TODO,
                priority=TaskPriority(item.priority),
                due_at=due_local.astimezone(UTC),
                due_has_time=False,
                assignee_id=assignee_id,
                recurrence=item.recurrence,
                label_ids=[labels[n.lower()] for n in item.labels if n.lower() in labels],
                requires_approval=item.requires_approval,
            ),
            actor_id,
        )
        required = {r.strip() for r in item.required_checklist}
        for entry in item.checklist:
            if entry.strip():
                await tasks.add_checklist_item(
                    created.id,
                    ChecklistItemCreate(title=entry.strip()[:255], is_required=entry.strip() in required),
                    actor_id,
                )
        return created

    async def instantiate(self, payload: InstantiateRequest, actor_id: UUID) -> UUID:
        from app.services.project import ProjectService
        from app.services.task import TaskService

        done = await self._already_done("PROJECT_CREATED_FROM_TEMPLATE", payload.request_id, actor_id)
        if done is not None:
            return done
        template = await self.get(payload.template_id)
        if template.kind != "PROJECT":
            raise PulseError(code="TEMPLATE_KIND", message="Este é um modelo de tarefa.", status_code=422)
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
        labels = await self._labels_by_name({n for i in template.items for n in i.labels})
        for item in template.items:
            await self._create_task(
                tasks, item, project_id=project.id, assignee_id=payload.assignee_id, start=payload.start_date, tz=tz, labels=labels, actor_id=actor_id
            )
        await self.audit.record(
            actor_id=actor_id,
            entity_type="PROJECT",
            entity_id=project.id,
            action="PROJECT_CREATED_FROM_TEMPLATE",
            metadata_json={"template_id": template.id, "template": template.name, "request_id": payload.request_id},
        )
        return project.id

    async def instantiate_task(self, payload: InstantiateTaskRequest, actor_id: UUID) -> UUID:
        from app.services.task import TaskService

        done = await self._already_done("TASK_CREATED_FROM_TEMPLATE", payload.request_id, actor_id)
        if done is not None:
            return done
        template = await self.get(payload.template_id)
        if template.kind != "TASK" or not template.items:
            raise PulseError(code="TEMPLATE_KIND", message="Escolha um modelo de tarefa.", status_code=422)
        if payload.project_id is not None:
            exists = await self.session.scalar(
                select(Project.id).where(Project.id == payload.project_id, Project.organization_id == self.organization_id)
            )
            if exists is None:
                raise NotFoundError(code="PROJECT_NOT_FOUND", message="Projeto não encontrado.")
        tz = await self._timezone()
        start = payload.start_date or datetime.now(tz).date()
        tasks = TaskService(self.session, self.organization_id, timezone_name=str(tz))
        item = template.items[0]
        created = await self._create_task(
            tasks,
            item,
            project_id=payload.project_id,
            assignee_id=payload.assignee_id,
            start=start,
            tz=tz,
            labels=await self._labels_by_name(set(item.labels)),
            actor_id=actor_id,
            title=payload.title,
        )
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=created.id,
            action="TASK_CREATED_FROM_TEMPLATE",
            metadata_json={"template_id": template.id, "template": template.name, "request_id": payload.request_id},
        )
        return created.id

    # --------------------------------------------------------------- save as
    async def _save(self, *, kind: str, name: str, description, color: str, items: list[dict], actor_id: UUID) -> TemplateOut:
        row = ProjectTemplate(
            organization_id=self.organization_id,
            kind=kind,
            name=name.strip(),
            description=description,
            color=color,
            items=items,
            created_by=actor_id,
        )
        self.session.add(row)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id, entity_type="TEMPLATE", entity_id=row.id, action="TEMPLATE_CREATED", metadata_json={"name": row.name, "kind": kind}
        )
        return _row_out(row)

    async def _items_from_tasks(self, tasks: list[Task], base: date | None, tz) -> list[dict]:
        def local_date(dt: datetime | None) -> date | None:
            if dt is None:
                return None
            return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).astimezone(tz).date()

        ids = [t.id for t in tasks] or [UUID(int=0)]
        checklists: dict[UUID, list[tuple[str, bool]]] = {}
        for task_id, title, required in (
            await self.session.execute(
                select(TaskChecklist.task_id, TaskChecklist.title, TaskChecklist.is_required)
                .where(TaskChecklist.task_id.in_(ids))
                .order_by(TaskChecklist.position.asc())
            )
        ).all():
            checklists.setdefault(task_id, []).append((title, bool(required)))
        labels: dict[UUID, list[str]] = {}
        for task_id, name in (
            await self.session.execute(
                select(TaskLabelAssignment.task_id, TaskLabel.name)
                .join(TaskLabel, TaskLabel.id == TaskLabelAssignment.label_id)
                .where(TaskLabelAssignment.task_id.in_(ids))
            )
        ).all():
            labels.setdefault(task_id, []).append(name)

        items = []
        for t in tasks:
            due = local_date(t.due_at)
            offset = max(0, (due - base).days) if (due and base) else 0
            cl = checklists.get(t.id, [])[:50]
            items.append(
                TemplateItem(
                    title=t.title,
                    description=t.description,
                    offset_days=min(offset, 730),
                    priority=t.priority,
                    recurrence=t.recurrence,
                    checklist=[c for c, _ in cl],
                    required_checklist=[c for c, req in cl if req],
                    labels=labels.get(t.id, [])[:10],
                    requires_approval=bool(t.requires_approval),
                ).model_dump()
            )
        return items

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
        dates = [(t.due_at if t.due_at.tzinfo else t.due_at.replace(tzinfo=UTC)).astimezone(tz).date() for t in tasks if t.due_at]
        start = project.start_at
        base = (start if start.tzinfo else start.replace(tzinfo=UTC)).astimezone(tz).date() if start else (min(dates) if dates else None)
        items = await self._items_from_tasks(tasks, base, tz)
        return await self._save(
            kind="PROJECT",
            name=payload.name or project.name,
            description=payload.description if payload.description is not None else project.description,
            color=project.color,
            items=items,
            actor_id=actor_id,
        )

    async def save_from_task(self, payload: SaveTaskAsTemplateRequest, actor_id: UUID) -> TemplateOut:
        task = await self.session.scalar(
            select(Task).where(Task.id == payload.task_id, Task.organization_id == self.organization_id)
        )
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Tarefa não encontrada.")
        tz = await self._timezone()
        created = (task.created_at if task.created_at.tzinfo else task.created_at.replace(tzinfo=UTC)).astimezone(tz).date()
        items = await self._items_from_tasks([task], created, tz)
        return await self._save(kind="TASK", name=payload.name or task.title, description=task.description, color="#6366F1", items=items, actor_id=actor_id)

    # ------------------------------------------------------------- manage
    async def update(self, template_id: str, payload: TemplateUpdate, actor_id: UUID) -> TemplateOut:
        if template_id.startswith(BUILTIN_PREFIX):
            raise PulseError(code="TEMPLATE_BUILTIN", message="Duplique o modelo pronto para editá-lo.", status_code=422)
        row = await self._row(template_id)
        data = payload.model_dump(exclude_unset=True)
        if "items" in data and data["items"] is not None:
            if row.kind == "TASK" and len(data["items"]) != 1:
                raise PulseError(code="TEMPLATE_KIND", message="Um modelo de tarefa tem exatamente uma tarefa.", status_code=422)
            row.items = [TemplateItem(**i).model_dump() for i in data["items"]]
        for field in ("name", "description", "color"):
            if field in data and data[field] is not None:
                setattr(row, field, data[field])
        await self.session.flush()
        await self.audit.record(actor_id=actor_id, entity_type="TEMPLATE", entity_id=row.id, action="TEMPLATE_UPDATED", metadata_json={"name": row.name})
        return _row_out(row)

    async def duplicate(self, template_id: str, actor_id: UUID) -> TemplateOut:
        source = await self.get(template_id)
        return await self._save(
            kind=source.kind,
            name=f"Cópia de {source.name}"[:160],
            description=source.description,
            color=source.color,
            items=[i.model_dump() for i in source.items],
            actor_id=actor_id,
        )

    async def set_archived(self, template_id: str, archived: bool, actor_id: UUID) -> TemplateOut:
        if template_id.startswith(BUILTIN_PREFIX):
            raise PulseError(code="TEMPLATE_BUILTIN", message="Os modelos prontos não podem ser arquivados.", status_code=422)
        row = await self._row(template_id)
        row.archived_at = datetime.now(UTC) if archived else None
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TEMPLATE",
            entity_id=row.id,
            action="TEMPLATE_ARCHIVED" if archived else "TEMPLATE_RESTORED",
            metadata_json={"name": row.name},
        )
        return _row_out(row)
