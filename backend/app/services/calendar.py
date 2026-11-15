"""Calendar & Agenda Query Service for PULSE."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import TaskDeadlineService
from app.domain.enums import TaskPriority, TaskStatus
from app.models.task import Task, TaskAssignee
from app.repositories.task import TaskRepository
from app.schemas.task import TaskResponse
from app.services.task import enrich_task


class CalendarService:
    def __init__(
        self,
        session: AsyncSession,
        organization_id: UUID,
        timezone_name: str = "UTC",
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.timezone_name = timezone_name
        self.repo = TaskRepository(session, organization_id)

    async def list_events(
        self,
        *,
        start: datetime,
        end: datetime,
        project_id: UUID | None = None,
        team_id: UUID | None = None,
        assignee_id: UUID | None = None,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        include_overdue: bool = True,
    ) -> list[TaskResponse]:
        start_utc = TaskDeadlineService._ensure_utc(start)
        end_utc = TaskDeadlineService._ensure_utc(end)

        date_window = or_(
            and_(Task.due_at >= start_utc, Task.due_at <= end_utc),
            and_(Task.start_at >= start_utc, Task.start_at <= end_utc),
        )
        if include_overdue:
            date_window = or_(
                date_window,
                and_(
                    Task.due_at < start_utc,
                    Task.status.notin_([TaskStatus.DONE.value, TaskStatus.CANCELLED.value]),
                ),
            )

        conditions = [
            Task.organization_id == self.organization_id,
            date_window,
        ]
        if project_id is not None:
            conditions.append(Task.project_id == project_id)
        if team_id is not None:
            conditions.append(Task.team_id == team_id)
        if status is not None:
            conditions.append(Task.status == status.value)
        if priority is not None:
            conditions.append(Task.priority == priority.value)

        stmt = select(Task).where(*conditions)
        if assignee_id is not None:
            stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.user_id == assignee_id,
            )

        stmt = stmt.order_by(Task.due_at.asc().nulls_last(), Task.created_at.asc()).limit(300)
        res = await self.session.execute(stmt)
        tasks = list(res.scalars().all())
        if not tasks:
            return []

        task_ids = [t.id for t in tasks]
        project_ids = list({t.project_id for t in tasks if t.project_id is not None})
        projects_map = await self.repo.get_projects_map(project_ids)
        assignees_map = await self.repo.get_primary_assignees_map(task_ids)
        participants_map = await self.repo.get_participants_map(task_ids)
        labels_map = await self.repo.get_labels_map(task_ids)
        checklist_counts_map = await self.repo.get_checklist_counts_map(task_ids)
        dependency_stats_map = await self.repo.get_dependency_stats_map(task_ids)

        return [
            enrich_task(
                t,
                projects_map,
                assignees_map,
                participants_map=participants_map,
                labels_map=labels_map,
                checklist_counts_map=checklist_counts_map,
                dependency_stats_map=dependency_stats_map,
                timezone_name=self.timezone_name,
            )
            for t in tasks
        ]

