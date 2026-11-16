"""Exports: tasks to Excel (same filters as the task list)."""

import re
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.config import get_settings
from app.core.database import get_db_session
from app.domain.enums import TaskPriority, TaskStatus
from app.models.project import Project
from app.services.exports import MAX_ROWS, build_tasks_xlsx
from app.services.task import TaskService

router = APIRouter(prefix="/exports", tags=["exports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/tasks.xlsx")
async def export_tasks_xlsx(
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    label_id: UUID | None = Query(default=None),
    assignee_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    assigned_to_me: bool = Query(default=False),
    deadline_state: str | None = Query(default=None, max_length=20),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    page = await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_tasks(
        status=status_filter,
        priority=priority,
        project_id=project_id,
        label_id=label_id,
        search=search,
        assigned_user_id=auth.user.id if assigned_to_me else assignee_id,
        limit=MAX_ROWS,
        offset=0,
    )
    items = [t for t in page.items if not deadline_state or str(getattr(t.deadline_state, "value", t.deadline_state)) == deadline_state]
    title = "Tarefas"
    if project_id is not None:
        name = await session.scalar(
            select(Project.name).where(Project.id == project_id, Project.organization_id == auth.organization.id)
        )
        title = f"Projeto {name}" if name else title
    body = build_tasks_xlsx(items, title=title, timezone_name=auth.user.timezone, frontend_url=get_settings().frontend_url)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower().encode("ascii", "ignore").decode()).strip("-") or "tarefas"
    filename = f"pulse-{slug}-{datetime.now():%Y-%m-%d}.xlsx"
    return Response(content=body, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
