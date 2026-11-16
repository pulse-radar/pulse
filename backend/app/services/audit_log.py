"""Workspace audit trail for owners/admins: who did what, when, on which item."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import DEFAULT_TIMEZONE, resolve_zoneinfo
from app.models.audit import ActivityLog
from app.models.project import Project
from app.models.project_template import ProjectTemplate
from app.models.task import Task
from app.models.user import User

Category = Literal["tasks", "projects", "people", "files", "templates", "imports", "security"]

# Action prefixes per filter category (actions are stable strings recorded by the services).
CATEGORY_PREFIXES: dict[str, tuple[str, ...]] = {
    "tasks": ("TASK_", "CHECKLIST_", "COMMENT_", "DEPENDENCY_", "APPROVAL_"),
    "projects": ("PROJECT_",),
    "people": ("MEMBER_", "INVITATION_", "TEAM_", "ORGANIZATION_"),
    "files": ("ATTACHMENT_",),
    "templates": ("TEMPLATE_",),
    "imports": ("IMPORT_",),
    "security": ("AUTH_", "MFA_"),
}

MAX_EXPORT_ROWS = 5000


class AuditEntry(BaseModel):
    id: UUID
    created_at: datetime
    action: str
    entity_type: str
    entity_id: UUID
    entity_label: str | None
    actor_id: UUID | None
    actor_name: str | None
    metadata: dict | None


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int


class AuditLogService:
    def __init__(self, session: AsyncSession, organization_id: UUID, timezone_name: str | None = None) -> None:
        self.session = session
        self.organization_id = organization_id
        self.tz = resolve_zoneinfo(timezone_name or DEFAULT_TIMEZONE)

    def _filtered(
        self,
        stmt,
        *,
        category: str | None,
        actor_id: UUID | None,
        entity_id: UUID | None,
        since: date | None,
        until: date | None,
    ):
        stmt = stmt.where(ActivityLog.organization_id == self.organization_id)
        if category in CATEGORY_PREFIXES:
            from sqlalchemy import or_

            stmt = stmt.where(or_(*[ActivityLog.action.startswith(p) for p in CATEGORY_PREFIXES[category]]))
        if actor_id is not None:
            stmt = stmt.where(ActivityLog.actor_id == actor_id)
        if entity_id is not None:
            stmt = stmt.where(ActivityLog.entity_id == entity_id)
        if since is not None:
            stmt = stmt.where(ActivityLog.created_at >= datetime.combine(since, time(0), tzinfo=self.tz))
        if until is not None:
            stmt = stmt.where(ActivityLog.created_at < datetime.combine(until + timedelta(days=1), time(0), tzinfo=self.tz))
        return stmt

    async def _labels(self, rows: list[ActivityLog]) -> dict[UUID, str]:
        """Human name of each affected item (task title, project, person, template)."""
        ids = {r.entity_id for r in rows}
        labels: dict[UUID, str] = {}
        if not ids:
            return labels
        for model, column in ((Task, Task.title), (Project, Project.name), (ProjectTemplate, ProjectTemplate.name)):
            found = await self.session.execute(
                select(model.id, column).where(model.id.in_(ids), model.organization_id == self.organization_id)
            )
            labels.update({i: name for i, name in found.all()})
        people = await self.session.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
        labels.update({i: name for i, name in people.all()})
        return labels

    async def list(
        self,
        *,
        category: str | None = None,
        actor_id: UUID | None = None,
        entity_id: UUID | None = None,
        since: date | None = None,
        until: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AuditPage:
        filters = {"category": category, "actor_id": actor_id, "entity_id": entity_id, "since": since, "until": until}
        total = await self.session.scalar(self._filtered(select(func.count(ActivityLog.id)), **filters))
        rows = (
            await self.session.execute(
                self._filtered(select(ActivityLog, User.full_name).outerjoin(User, User.id == ActivityLog.actor_id), **filters)
                .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        labels = await self._labels([r for r, _ in rows])
        items = []
        for log, actor_name in rows:
            meta = log.metadata_json or {}
            label = labels.get(log.entity_id) or meta.get("title") or meta.get("name") or meta.get("template")
            items.append(
                AuditEntry(
                    id=log.id,
                    created_at=log.created_at,
                    action=log.action,
                    entity_type=log.entity_type,
                    entity_id=log.entity_id,
                    entity_label=label,
                    actor_id=log.actor_id,
                    actor_name=actor_name,
                    metadata=log.metadata_json,
                )
            )
        return AuditPage(items=items, total=int(total or 0))

    async def export_csv(self, **filters) -> str:
        page = await self.list(**filters, limit=MAX_EXPORT_ROWS, offset=0)
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["Data", "Quem", "Ação", "Tipo", "Item"])
        for e in page.items:
            when = e.created_at if e.created_at.tzinfo else e.created_at.replace(tzinfo=self.tz)
            writer.writerow(
                [when.astimezone(self.tz).strftime("%d/%m/%Y %H:%M"), e.actor_name or "Sistema", e.action, e.entity_type, e.entity_label or ""]
            )
        return "﻿" + buf.getvalue()  # BOM: Excel opens accents correctly
