from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import TaskPriority, TaskStatus
from app.models.audit import ActivityLog
from app.models.project import Project
from app.models.task import (
    Task,
    TaskAssignee,
    TaskChecklist,
    TaskComment,
    TaskDependency,
    TaskLabel,
    TaskLabelAssignment,
)
from app.models.user import User
from app.repositories.base import TenantRepository


class TaskRepository(TenantRepository[Task]):
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        super().__init__(session, Task, organization_id)

    async def list_filtered(
        self,
        *,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        project_id: UUID | None = None,
        team_id: UUID | None = None,
        label_id: UUID | None = None,
        search: str | None = None,
        assigned_user_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Task], int]:
        conditions = [Task.organization_id == self.organization_id]

        if status is not None:
            conditions.append(Task.status == status.value)
        if priority is not None:
            conditions.append(Task.priority == priority.value)
        if project_id is not None:
            conditions.append(Task.project_id == project_id)
        if team_id is not None:
            conditions.append(Task.team_id == team_id)
        if label_id is not None:
            label_subquery = select(TaskLabelAssignment.task_id).where(
                TaskLabelAssignment.organization_id == self.organization_id,
                TaskLabelAssignment.label_id == label_id,
            )
            conditions.append(Task.id.in_(label_subquery))
        if search:
            pattern = f"%{search.strip()}%"
            conditions.append(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))

        if assigned_user_id is not None:
            assigned_subquery = select(TaskAssignee.task_id).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.user_id == assigned_user_id,
            )
            conditions.append(Task.id.in_(assigned_subquery))

        count_res = await self.session.execute(select(func.count(Task.id)).where(*conditions))
        total = int(count_res.scalar_one())

        rows_res = await self.session.execute(
            select(Task)
            .where(*conditions)
            .order_by(Task.position.asc(), Task.due_at.asc().nulls_last(), Task.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows_res.scalars().all()), total

    async def list_all_for_org(self) -> list[Task]:
        result = await self.session.execute(
            select(Task)
            .where(Task.organization_id == self.organization_id)
            .order_by(Task.position.asc(), Task.due_at.asc().nulls_last(), Task.created_at.desc())
        )
        return list(result.scalars().all())

    async def list_column_tasks(self, status_value: str) -> list[Task]:
        result = await self.session.execute(
            select(Task)
            .where(Task.organization_id == self.organization_id, Task.status == status_value)
            .order_by(Task.position.asc(), Task.created_at.asc())
        )
        return list(result.scalars().all())

    async def create(self, task: Task) -> Task:
        self.session.add(task)
        await self.session.flush()
        return task

    async def delete_task(self, task: Task) -> None:
        await self.session.delete(task)
        await self.session.flush()

    async def set_primary_assignee(self, task_id: UUID, user_id: UUID | None) -> None:
        await self.session.execute(
            delete(TaskAssignee).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.task_id == task_id,
                TaskAssignee.role == "PRIMARY",
            )
        )
        if user_id is not None:
            self.session.add(
                TaskAssignee(
                    organization_id=self.organization_id,
                    task_id=task_id,
                    user_id=user_id,
                    role="PRIMARY",
                )
            )
        await self.session.flush()

    async def set_participants(self, task_id: UUID, user_ids: list[UUID]) -> None:
        # The unique constraint is on (task_id, user_id), regardless of role.
        # A task's PRIMARY assignee therefore cannot also be a PARTICIPANT.
        primary_user_id = await self.session.scalar(
            select(TaskAssignee.user_id).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.task_id == task_id,
                TaskAssignee.role == "PRIMARY",
            )
        )

        participant_ids = [
            uid for uid in dict.fromkeys(user_ids) if uid != primary_user_id
        ]

        await self.session.execute(
            delete(TaskAssignee).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.task_id == task_id,
                TaskAssignee.role == "PARTICIPANT",
            )
        )
        for uid in participant_ids:
            self.session.add(
                TaskAssignee(
                    organization_id=self.organization_id,
                    task_id=task_id,
                    user_id=uid,
                    role="PARTICIPANT",
                )
            )
        await self.session.flush()

    async def get_primary_assignees_map(self, task_ids: list[UUID]) -> dict[UUID, User]:
        if not task_ids:
            return {}
        result = await self.session.execute(
            select(TaskAssignee.task_id, User)
            .join(User, User.id == TaskAssignee.user_id)
            .where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.task_id.in_(task_ids),
                TaskAssignee.role == "PRIMARY",
            )
        )
        return {task_id: user for task_id, user in result.all()}

    async def get_participants_map(self, task_ids: list[UUID]) -> dict[UUID, list[tuple[User, str]]]:
        if not task_ids:
            return {}
        result = await self.session.execute(
            select(TaskAssignee.task_id, User, TaskAssignee.role)
            .join(User, User.id == TaskAssignee.user_id)
            .where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.task_id.in_(task_ids),
                TaskAssignee.role != "PRIMARY",
            )
        )
        grouped: dict[UUID, list[tuple[User, str]]] = {}
        for task_id, user, role in result.all():
            grouped.setdefault(task_id, []).append((user, role))
        return grouped

    async def get_projects_map(self, project_ids: list[UUID]) -> dict[UUID, Project]:
        if not project_ids:
            return {}
        result = await self.session.execute(
            select(Project).where(
                Project.organization_id == self.organization_id,
                Project.id.in_(project_ids),
            )
        )
        return {proj.id: proj for proj in result.scalars().all()}

    async def get_labels_map(self, task_ids: list[UUID]) -> dict[UUID, list[TaskLabel]]:
        if not task_ids:
            return {}
        result = await self.session.execute(
            select(TaskLabelAssignment.task_id, TaskLabel)
            .join(TaskLabel, TaskLabel.id == TaskLabelAssignment.label_id)
            .where(
                TaskLabelAssignment.organization_id == self.organization_id,
                TaskLabelAssignment.task_id.in_(task_ids),
            )
            .order_by(TaskLabel.name.asc())
        )
        grouped: dict[UUID, list[TaskLabel]] = {}
        for task_id, label in result.all():
            grouped.setdefault(task_id, []).append(label)
        return grouped

    async def get_checklist_counts_map(self, task_ids: list[UUID]) -> dict[UUID, tuple[int, int]]:
        if not task_ids:
            return {}
        result = await self.session.execute(
            select(TaskChecklist.task_id, TaskChecklist.is_completed)
            .where(
                TaskChecklist.organization_id == self.organization_id,
                TaskChecklist.task_id.in_(task_ids),
            )
        )
        counts: dict[UUID, list[int]] = {}
        for task_id, is_completed in result.all():
            entry = counts.setdefault(task_id, [0, 0])
            entry[0] += 1
            if is_completed:
                entry[1] += 1
        return {tid: (v[0], v[1]) for tid, v in counts.items()}

    async def get_dependency_stats_map(
        self, task_ids: list[UUID]
    ) -> dict[UUID, tuple[int, int, int]]:
        """Returns {task_id: (blocked_by_count, blocking_count, unresolved_blocked_by_count)}."""
        if not task_ids:
            return {}
        deps_res = await self.session.execute(
            select(TaskDependency, Task.status)
            .join(Task, Task.id == TaskDependency.depends_on_task_id)
            .where(
                TaskDependency.organization_id == self.organization_id,
                or_(
                    TaskDependency.task_id.in_(task_ids),
                    TaskDependency.depends_on_task_id.in_(task_ids),
                ),
            )
        )
        stats: dict[UUID, list[int]] = {tid: [0, 0, 0] for tid in task_ids}
        for dep, upstream_status in deps_res.all():
            if dep.task_id in stats:
                stats[dep.task_id][0] += 1
                if upstream_status != TaskStatus.DONE.value:
                    stats[dep.task_id][2] += 1
            if dep.depends_on_task_id in stats:
                stats[dep.depends_on_task_id][1] += 1
        return {tid: (v[0], v[1], v[2]) for tid, v in stats.items()}

    # --- Checklists ---
    async def list_checklists(self, task_id: UUID) -> list[TaskChecklist]:
        result = await self.session.execute(
            select(TaskChecklist)
            .where(
                TaskChecklist.organization_id == self.organization_id,
                TaskChecklist.task_id == task_id,
            )
            .order_by(TaskChecklist.position.asc(), TaskChecklist.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_checklist_item(self, task_id: UUID, item_id: UUID) -> TaskChecklist | None:
        result = await self.session.execute(
            select(TaskChecklist).where(
                TaskChecklist.organization_id == self.organization_id,
                TaskChecklist.task_id == task_id,
                TaskChecklist.id == item_id,
            )
        )
        return result.scalar_one_or_none()

    # --- Dependencies ---
    async def list_all_dependencies_for_org(self) -> list[TaskDependency]:
        result = await self.session.execute(
            select(TaskDependency).where(TaskDependency.organization_id == self.organization_id)
        )
        return list(result.scalars().all())

    async def get_dependency(self, task_id: UUID, depends_on_task_id: UUID) -> TaskDependency | None:
        result = await self.session.execute(
            select(TaskDependency).where(
                TaskDependency.organization_id == self.organization_id,
                TaskDependency.task_id == task_id,
                TaskDependency.depends_on_task_id == depends_on_task_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_dependency_by_id(self, dependency_id: UUID) -> TaskDependency | None:
        result = await self.session.execute(
            select(TaskDependency).where(
                TaskDependency.organization_id == self.organization_id,
                TaskDependency.id == dependency_id,
            )
        )
        return result.scalar_one_or_none()

    # --- Comments ---
    async def list_comments(self, task_id: UUID) -> list[tuple[TaskComment, str | None]]:
        result = await self.session.execute(
            select(TaskComment, User.full_name)
            .outerjoin(User, User.id == TaskComment.author_id)
            .where(
                TaskComment.organization_id == self.organization_id,
                TaskComment.task_id == task_id,
            )
            .order_by(TaskComment.created_at.asc())
        )
        return list(result.all())

    async def get_comment(self, task_id: UUID, comment_id: UUID) -> TaskComment | None:
        result = await self.session.execute(
            select(TaskComment).where(
                TaskComment.organization_id == self.organization_id,
                TaskComment.task_id == task_id,
                TaskComment.id == comment_id,
            )
        )
        return result.scalar_one_or_none()

    # --- Activities ---
    async def list_task_activities(self, task_id: UUID) -> list[tuple[ActivityLog, str | None]]:
        result = await self.session.execute(
            select(ActivityLog, User.full_name)
            .outerjoin(User, User.id == ActivityLog.actor_id)
            .where(
                ActivityLog.organization_id == self.organization_id,
                ActivityLog.entity_type == "TASK",
                ActivityLog.entity_id == task_id,
            )
            .order_by(ActivityLog.created_at.desc())
        )
        return list(result.all())
