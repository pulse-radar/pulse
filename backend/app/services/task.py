from datetime import UTC, datetime, time
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, PulseError
from app.domain.deadline import DEFAULT_TIMEZONE, TaskDeadlineService, resolve_zoneinfo
from app.domain.enums import MembershipRole, TaskPriority, TaskStatus
from app.domain.recurrence import describe as describe_recurrence
from app.domain.recurrence import first_occurrence, next_occurrence
from app.domain.risk import RiskInput, TaskRiskService
from app.models.project import Project
from app.models.task import (
    Task,
    TaskChecklist,
    TaskComment,
    TaskDependency,
    TaskLabel,
    TaskLabelAssignment,
)
from app.models.user import User
from app.repositories.audit import ActivityLogRepository
from app.repositories.label import LabelRepository
from app.repositories.organization import MembershipRepository
from app.repositories.project import ProjectRepository
from app.repositories.task import TaskRepository
from app.repositories.team import TeamRepository
from app.services.reminders import ReminderSchedulerService
from app.schemas.label import LabelResponse
from app.schemas.task import (
    ChecklistItemCreate,
    ChecklistItemResponse,
    ChecklistItemUpdate,
    TaskActivityResponse,
    TaskAssigneeSummary,
    TaskCommentCreate,
    TaskCommentResponse,
    TaskCommentUpdate,
    TaskCreate,
    TaskDependenciesResponse,
    TaskDependencyNode,
    TaskListResponse,
    TaskMoveRequest,
    TaskParticipantSummary,
    TaskProjectSummary,
    TaskResponse,
    TaskUpdate,
)

# Who can approve tasks that require approval.
APPROVER_ROLES = (MembershipRole.OWNER.value, MembershipRole.ADMIN.value)


def enrich_task(
    task: Task,
    projects_map: dict[UUID, Project],
    assignees_map: dict[UUID, User],
    participants_map: dict[UUID, list[tuple[User, str]]] | None = None,
    labels_map: dict[UUID, list[TaskLabel]] | None = None,
    checklist_counts_map: dict[UUID, tuple[int, int]] | None = None,
    dependency_stats_map: dict[UUID, tuple[int, int, int]] | None = None,
    now: datetime | None = None,
    timezone_name: str = DEFAULT_TIMEZONE,
) -> TaskResponse:
    status_enum = TaskStatus(task.status)
    priority_enum = TaskPriority(task.priority)
    due_has_time = getattr(task, "due_has_time", True)

    deadline = TaskDeadlineService.evaluate(
        due_at=task.due_at,
        status=status_enum,
        now=now,
        timezone_name=timezone_name,
        due_has_time=due_has_time,
    )
    assignee_user = assignees_map.get(task.id)
    cl_total, cl_completed = (checklist_counts_map or {}).get(task.id, (0, 0))
    blocked_by_count, blocking_count, unresolved_blocked = (dependency_stats_map or {}).get(
        task.id, (0, 0, 0)
    )
    overdue_days = (
        max(0, (deadline.overdue_seconds or 0) // 86400)
        if deadline.overdue_seconds
        else 0
    )

    risk = TaskRiskService.calculate(
        RiskInput(
            deadline_state=deadline.state,
            priority=priority_enum,
            has_assignee=assignee_user is not None,
            pending_subtasks=max(0, cl_total - cl_completed),
            total_subtasks=cl_total,
            blocked_by_count=unresolved_blocked,
            blocking_count=blocking_count,
            overdue_days=overdue_days,
            is_blocked_status=(status_enum == TaskStatus.BLOCKED),
        )
    )

    project_obj = projects_map.get(task.project_id) if task.project_id else None
    part_list = (participants_map or {}).get(task.id, [])
    lbl_list = (labels_map or {}).get(task.id, [])

    return TaskResponse(
        id=task.id,
        organization_id=task.organization_id,
        project_id=task.project_id,
        team_id=task.team_id,
        title=task.title,
        description=task.description,
        status=status_enum,
        priority=priority_enum,
        position=task.position,
        version=task.version,
        start_at=getattr(task, "start_at", None),
        due_at=task.due_at,
        due_has_time=due_has_time,
        completed_at=task.completed_at,
        created_by=task.created_by,
        recurrence=getattr(task, "recurrence", None),
        recurrence_label=describe_recurrence(getattr(task, "recurrence", None)),
        requires_approval=bool(getattr(task, "requires_approval", False)),
        approval_status=getattr(task, "approval_status", None),
        approval_note=getattr(task, "approval_note", None),
        approval_requested_by=getattr(task, "approval_requested_by", None),
        approval_requested_at=getattr(task, "approval_requested_at", None),
        approval_decided_by=getattr(task, "approval_decided_by", None),
        approval_decided_at=getattr(task, "approval_decided_at", None),
        created_at=task.created_at,
        updated_at=task.updated_at,
        deadline_state=deadline.state,
        seconds_remaining=deadline.seconds_remaining,
        overdue_seconds=deadline.overdue_seconds,
        days_until_due=deadline.days_until_due,
        risk_score=risk.score,
        risk_level=risk.level,
        risk_factors=list(risk.factors),
        risk_reasons=list(risk.reasons),
        project=(
            TaskProjectSummary(
                id=project_obj.id,
                name=project_obj.name,
                color=project_obj.color,
            )
            if project_obj
            else None
        ),
        assignee=(
            TaskAssigneeSummary(
                id=assignee_user.id,
                full_name=assignee_user.full_name,
                email=assignee_user.email,
            )
            if assignee_user
            else None
        ),
        participants=[
            TaskParticipantSummary(
                user_id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=role,
            )
            for u, role in part_list
        ],
        labels=[LabelResponse.model_validate(lbl) for lbl in lbl_list],
        checklist_total=cl_total,
        checklist_completed=cl_completed,
        progress_percent=round(100 * cl_completed / cl_total) if cl_total else None,
        blocked_by_count=blocked_by_count,
        blocking_count=blocking_count,
        is_blocked_by_dependencies=unresolved_blocked > 0,
    )


class TaskService:
    def __init__(
        self,
        session: AsyncSession,
        organization_id: UUID,
        timezone_name: str = DEFAULT_TIMEZONE,
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.timezone_name = timezone_name
        self.repo = TaskRepository(session, organization_id)
        self.projects = ProjectRepository(session, organization_id)
        self.teams = TeamRepository(session, organization_id)
        self.labels = LabelRepository(session, organization_id)
        self.memberships = MembershipRepository(session)
        self.audit = ActivityLogRepository(session, organization_id)
        self.reminders = ReminderSchedulerService(session, organization_id)

    async def _validate_project(self, project_id: UUID | None) -> None:
        if project_id is None:
            return
        if await self.projects.get_by_id(project_id) is None:
            raise NotFoundError(
                code="PROJECT_NOT_FOUND",
                message="Project not found in this organization.",
            )

    async def _validate_team(self, team_id: UUID | None) -> None:
        if team_id is None:
            return
        if await self.teams.get_by_id(team_id) is None:
            raise NotFoundError(
                code="TEAM_NOT_FOUND",
                message="Team not found in this organization.",
            )

    async def _validate_org_user(self, user_id: UUID | None) -> None:
        if user_id is None:
            return
        if await self.memberships.get_user_membership(user_id, self.organization_id) is None:
            raise NotFoundError(
                code="ASSIGNEE_NOT_FOUND",
                message="User is not an active member of this organization.",
            )

    async def _check_dependency_block(
        self,
        task: Task,
        target_status: TaskStatus,
        override_blocked: bool,
        actor_role: str,
        actor_id: UUID,
    ) -> None:
        if target_status != TaskStatus.DONE:
            return
        required_open = await self.session.scalar(
            select(func.count(TaskChecklist.id)).where(
                TaskChecklist.organization_id == self.organization_id,
                TaskChecklist.task_id == task.id,
                TaskChecklist.is_required.is_(True),
                TaskChecklist.is_completed.is_(False),
            )
        )
        is_admin_actor = actor_role in (MembershipRole.OWNER.value, MembershipRole.ADMIN.value)
        if required_open and not (override_blocked and is_admin_actor):
            raise ConflictError(
                code="CHECKLIST_REQUIRED_OPEN",
                message=f"Conclua os itens obrigatórios do checklist antes de finalizar ({required_open} pendente(s)).",
            )
        stats = await self.repo.get_dependency_stats_map([task.id])
        _, _, unresolved = stats.get(task.id, (0, 0, 0))
        if unresolved == 0:
            return
        is_admin = actor_role in (MembershipRole.OWNER.value, MembershipRole.ADMIN.value)
        if override_blocked and is_admin:
            await self.audit.record(
                actor_id=actor_id,
                entity_type="TASK",
                entity_id=task.id,
                action="DEPENDENCY_BLOCK_OVERRIDDEN",
                metadata_json={"unresolved_dependencies": unresolved},
            )
            return
        raise ConflictError(
            code="DEPENDENCY_BLOCKED",
            message="This task cannot be completed while required upstream dependencies remain open.",
        )

    async def _enrich_many(self, tasks: list[Task]) -> list[TaskResponse]:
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
        now = datetime.now(UTC)
        return [
            enrich_task(
                t,
                projects_map,
                assignees_map,
                participants_map=participants_map,
                labels_map=labels_map,
                checklist_counts_map=checklist_counts_map,
                dependency_stats_map=dependency_stats_map,
                now=now,
                timezone_name=self.timezone_name,
            )
            for t in tasks
        ]

    async def list_tasks(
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
    ) -> TaskListResponse:
        tasks, total = await self.repo.list_filtered(
            status=status,
            priority=priority,
            project_id=project_id,
            team_id=team_id,
            label_id=label_id,
            search=search,
            assigned_user_id=assigned_user_id,
            limit=limit,
            offset=offset,
        )
        enriched = await self._enrich_many(tasks)
        return TaskListResponse(items=enriched, total=total, limit=limit, offset=offset)

    async def get_task(self, task_id: UUID) -> TaskResponse:
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        enriched = await self._enrich_many([task])
        return enriched[0]

    def _first_due(self, rule: str) -> tuple[datetime, bool]:
        tz = resolve_zoneinfo(self.timezone_name)
        day = first_occurrence(rule, datetime.now(tz).date())
        return datetime.combine(day, time(12, 0), tzinfo=tz).astimezone(UTC), False

    async def _spawn_next_occurrence(self, task: Task, actor_id: UUID) -> UUID | None:
        """Completing a recurring task creates its next occurrence (once per occurrence)."""
        if not task.recurrence or task.recurrence_next_id is not None:
            return None
        tz = resolve_zoneinfo(self.timezone_name)
        today = datetime.now(tz).date()
        if task.due_at is not None:
            due_local = (task.due_at if task.due_at.tzinfo else task.due_at.replace(tzinfo=UTC)).astimezone(tz)
            current, clock = due_local.date(), due_local.timetz().replace(tzinfo=None)
        else:
            current, clock = today, time(12, 0)
        nxt = next_occurrence(task.recurrence, current, today)
        due_at = datetime.combine(nxt, clock, tzinfo=tz).astimezone(UTC)

        assignees = await self.repo.get_primary_assignees_map([task.id])
        participants = await self.repo.get_participants_map([task.id])
        labels = await self.repo.get_labels_map([task.id])
        payload = TaskCreate(
            title=task.title,
            description=task.description,
            project_id=task.project_id,
            team_id=task.team_id,
            status=TaskStatus.TODO,
            priority=TaskPriority(task.priority),
            due_at=due_at,
            due_has_time=task.due_has_time,
            assignee_id=assignees[task.id].id if task.id in assignees else None,
            participant_ids=[u.id for u, _ in participants.get(task.id, [])],
            label_ids=[lbl.id for lbl in labels.get(task.id, [])],
            recurrence=task.recurrence,
        )
        created = await self.create_task(payload, actor_id)
        task.recurrence_next_id = created.id
        await self.session.flush()
        return created.id

    async def create_task(self, payload: TaskCreate, actor_id: UUID) -> TaskResponse:
        await self._validate_project(payload.project_id)
        await self._validate_team(payload.team_id)
        await self._validate_org_user(payload.assignee_id)

        column_tasks = await self.repo.list_column_tasks(payload.status.value)
        next_pos = (column_tasks[-1].position + 1) if column_tasks else 0

        completed_at = datetime.now(UTC) if payload.status == TaskStatus.DONE else None
        task = Task(
            organization_id=self.organization_id,
            project_id=payload.project_id,
            team_id=payload.team_id,
            title=payload.title.strip(),
            description=payload.description.strip() if payload.description else None,
            status=payload.status.value,
            priority=payload.priority.value,
            position=next_pos,
            version=1,
            start_at=payload.start_at,
            due_at=payload.due_at,
            due_has_time=payload.due_has_time,
            completed_at=completed_at,
            created_by=actor_id,
            recurrence=payload.recurrence,
            requires_approval=payload.requires_approval,
        )
        if task.recurrence and task.due_at is None:
            task.due_at, task.due_has_time = self._first_due(task.recurrence)
        await self.repo.create(task)
        if payload.assignee_id is not None:
            await self.repo.set_primary_assignee(task.id, payload.assignee_id)

        if payload.participant_ids:
            valid_participants = []
            for pid in payload.participant_ids:
                await self._validate_org_user(pid)
                if pid != payload.assignee_id:
                    valid_participants.append(pid)
            if valid_participants:
                await self.repo.set_participants(task.id, valid_participants)

        for lid in dict.fromkeys(payload.label_ids):
            if await self.labels.get_by_id(lid) is None:
                raise NotFoundError(code="LABEL_NOT_FOUND", message="Label not found.")
            self.session.add(
                TaskLabelAssignment(
                    organization_id=self.organization_id,
                    task_id=task.id,
                    label_id=lid,
                )
            )

        await self.reminders.sync_task_reminders(task)

        if payload.assignee_id is not None and payload.assignee_id != actor_id:
            from app.services.notifications import NotificationService

            await NotificationService(self.session, self.organization_id).notify_user(
                user_id=payload.assignee_id,
                notification_type="TASK_ASSIGNED",
                title="Nova tarefa atribuída",
                message=f"Você foi atribuído à tarefa \"{task.title}\".",
                entity_type="TASK",
                entity_id=task.id,
                idempotency_key=f"task_assigned:{task.id}:{payload.assignee_id}:v1",
            )

        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task.id,
            action="TASK_CREATED",
            metadata_json={"title": task.title, "priority": task.priority},
        )
        return await self.get_task(task.id)

    # --- Manager approval ---
    def _route_approval(
        self, task: Task, target: TaskStatus, actor_id: UUID, actor_role: str
    ) -> tuple[TaskStatus, str | None]:
        """Where a status change really goes, given the approval rule. Returns (status, event)."""
        if not task.requires_approval:
            return target, None
        now = datetime.now(UTC)
        if actor_role in APPROVER_ROLES:
            if target == TaskStatus.DONE:
                was_pending = task.approval_status == "PENDING"
                task.approval_status = "APPROVED"
                task.approval_decided_by = actor_id
                task.approval_decided_at = now
                return target, "APPROVED" if was_pending else None
            if task.approval_status == "PENDING" and target != TaskStatus.IN_REVIEW:
                task.approval_status = None
            return target, None
        if target in (TaskStatus.DONE, TaskStatus.IN_REVIEW):
            if task.approval_status == "PENDING":
                return TaskStatus.IN_REVIEW, None
            task.approval_status = "PENDING"
            task.approval_requested_by = actor_id
            task.approval_requested_at = now
            task.approval_note = None
            return TaskStatus.IN_REVIEW, "REQUESTED"
        if task.approval_status == "PENDING":
            task.approval_status = None
        return target, None

    async def _approvers(self, exclude: UUID | None) -> list[UUID]:
        from app.models.organization import Membership

        rows = await self.session.scalars(
            select(Membership.user_id).where(
                Membership.organization_id == self.organization_id,
                Membership.role.in_(list(APPROVER_ROLES)),
            )
        )
        return [u for u in rows if u != exclude]

    async def _after_approval_event(self, task: Task, event: str, actor_id: UUID) -> None:
        from app.services.notifications import NotificationService

        notif = NotificationService(self.session, self.organization_id)
        stamp = (task.approval_requested_at or datetime.now(UTC)).strftime("%Y%m%d%H%M%S")
        if event == "REQUESTED":
            await self.audit.record(
                actor_id=actor_id, entity_type="TASK", entity_id=task.id, action="APPROVAL_REQUESTED",
                metadata_json={"title": task.title},
            )
            for uid in await self._approvers(exclude=actor_id):
                await notif.notify_user(
                    user_id=uid,
                    notification_type="APPROVAL_REQUESTED",
                    title="Tarefa aguardando sua aprovação",
                    message=f"\"{task.title}\" foi concluída e precisa da sua aprovação.",
                    entity_type="TASK",
                    entity_id=task.id,
                    idempotency_key=f"approval_requested:{task.id}:{stamp}:{uid}",
                )
            return
        approved = event == "APPROVED"
        await self.audit.record(
            actor_id=actor_id, entity_type="TASK", entity_id=task.id,
            action="APPROVAL_APPROVED" if approved else "APPROVAL_REJECTED",
            metadata_json={"title": task.title, "note": task.approval_note},
        )
        requester = task.approval_requested_by
        if requester is not None and requester != actor_id:
            await notif.notify_user(
                user_id=requester,
                notification_type="APPROVAL_APPROVED" if approved else "APPROVAL_REJECTED",
                title="Tarefa aprovada ✅" if approved else "Tarefa devolvida para ajustes",
                message=(
                    f"\"{task.title}\" foi aprovada e concluída."
                    if approved
                    else f"\"{task.title}\" voltou para você: {task.approval_note or 'veja os comentários.'}"
                ),
                entity_type="TASK",
                entity_id=task.id,
                idempotency_key=f"approval_{event.lower()}:{task.id}:{stamp}",
            )

    async def list_pending_approvals(self) -> list[TaskResponse]:
        tasks = list(
            (
                await self.session.scalars(
                    select(Task)
                    .where(Task.organization_id == self.organization_id, Task.approval_status == "PENDING")
                    .order_by(Task.approval_requested_at.asc())
                    .limit(100)
                )
            ).all()
        )
        return await self._enrich_many(tasks)

    async def decide_approval(
        self, task_id: UUID, approve: bool, note: str | None, actor_id: UUID, actor_role: str
    ) -> TaskResponse:
        if actor_role not in APPROVER_ROLES:
            raise ForbiddenError(code="APPROVAL_MANAGERS_ONLY", message="Só gestores podem aprovar tarefas.")
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        if task.approval_status != "PENDING":
            raise ConflictError(code="APPROVAL_NOT_PENDING", message="Esta tarefa não está aguardando aprovação.")
        if approve:
            return await self.update_task(task.id, TaskUpdate(status=TaskStatus.DONE), actor_id, actor_role)
        text = (note or "").strip()
        task.status = TaskStatus.IN_PROGRESS.value
        task.completed_at = None
        task.approval_status = "REJECTED"
        task.approval_note = text or None
        task.approval_decided_by = actor_id
        task.approval_decided_at = datetime.now(UTC)
        task.version += 1
        await self.session.flush()
        await self.reminders.sync_task_reminders(task)
        if text:
            await self.add_comment(task.id, TaskCommentCreate(content=f"↩️ Devolvida para ajustes: {text}"), actor_id)
        await self._after_approval_event(task, "REJECTED", actor_id)
        return await self.get_task(task.id)

    async def update_task(
        self,
        task_id: UUID,
        payload: TaskUpdate,
        actor_id: UUID,
        actor_role: str = MembershipRole.MEMBER.value,
    ) -> TaskResponse:
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")

        if payload.expected_version is not None and payload.expected_version != task.version:
            raise ConflictError(
                code="VERSION_CONFLICT",
                message="Task was modified by another user. Reload and try again.",
            )

        if payload.title is not None:
            task.title = payload.title.strip()
        if payload.description is not None:
            task.description = payload.description.strip() or None

        if payload.clear_project:
            task.project_id = None
        elif payload.project_id is not None:
            await self._validate_project(payload.project_id)
            task.project_id = payload.project_id

        if payload.clear_team:
            task.team_id = None
        elif payload.team_id is not None:
            await self._validate_team(payload.team_id)
            task.team_id = payload.team_id

        old_due_at = task.due_at
        old_status = task.status

        if payload.clear_start_at:
            task.start_at = None
        elif payload.start_at is not None:
            task.start_at = payload.start_at

        if payload.clear_due_at:
            task.due_at = None
        elif payload.due_at is not None:
            task.due_at = payload.due_at

        if payload.due_has_time is not None:
            task.due_has_time = payload.due_has_time

        if payload.priority is not None:
            task.priority = payload.priority.value

        if payload.clear_recurrence:
            task.recurrence = None
        elif payload.recurrence is not None:
            task.recurrence = payload.recurrence
            if task.due_at is None:
                task.due_at, task.due_has_time = self._first_due(task.recurrence)

        if payload.requires_approval is not None and payload.requires_approval != task.requires_approval:
            if not payload.requires_approval and actor_role not in APPROVER_ROLES:
                raise ForbiddenError(
                    code="APPROVAL_MANAGERS_ONLY", message="Só gestores podem tirar a exigência de aprovação."
                )
            task.requires_approval = payload.requires_approval
            if not task.requires_approval and task.approval_status == "PENDING":
                task.approval_status = None

        approval_event: str | None = None
        if payload.status is not None and payload.status.value != task.status:
            await self._check_dependency_block(
                task, payload.status, payload.override_blocked, actor_role, actor_id
            )
            target, approval_event = self._route_approval(task, payload.status, actor_id, actor_role)
            if target.value != task.status:
                task.status = target.value
                if target == TaskStatus.DONE:
                    if task.completed_at is None:
                        task.completed_at = datetime.now(UTC)
                else:
                    task.completed_at = None

        if payload.clear_assignee:
            await self.repo.set_primary_assignee(task.id, None)
        elif payload.assignee_id is not None:
            await self._validate_org_user(payload.assignee_id)
            await self.repo.set_primary_assignee(task.id, payload.assignee_id)

        task.version += 1
        await self.session.flush()

        await self.reminders.sync_task_reminders(task)
        if task.status == TaskStatus.DONE.value and old_status != TaskStatus.DONE.value:
            await self._spawn_next_occurrence(task, actor_id)
        if approval_event:
            await self._after_approval_event(task, approval_event, actor_id)

        from app.services.notifications import NotificationService

        notif_svc = NotificationService(self.session, self.organization_id)
        if payload.assignee_id is not None and payload.assignee_id != actor_id:
            await notif_svc.notify_user(
                user_id=payload.assignee_id,
                notification_type="TASK_ASSIGNED",
                title="Tarefa atribuída a você",
                message=f"Você foi atribuído à tarefa \"{task.title}\".",
                entity_type="TASK",
                entity_id=task.id,
                idempotency_key=f"task_assigned:{task.id}:{payload.assignee_id}:v{task.version}",
            )
        if task.due_at != old_due_at and task.due_at is not None:
            assignees_map = await self.repo.get_primary_assignees_map([task.id])
            assignee = assignees_map.get(task.id)
            if assignee is not None and assignee.id != actor_id:
                await notif_svc.notify_user(
                    user_id=assignee.id,
                    notification_type="DEADLINE_CHANGED",
                    title="Prazo alterado",
                    message=f"O prazo da tarefa \"{task.title}\" foi atualizado.",
                    entity_type="TASK",
                    entity_id=task.id,
                    idempotency_key=f"deadline_changed:{task.id}:v{task.version}",
                )
        if task.status != old_status and task.status in (
            TaskStatus.BLOCKED.value,
            TaskStatus.DONE.value,
        ):
            assignees_map = await self.repo.get_primary_assignees_map([task.id])
            assignee = assignees_map.get(task.id)
            if assignee is not None and assignee.id != actor_id:
                await notif_svc.notify_user(
                    user_id=assignee.id,
                    notification_type=(
                        "TASK_BLOCKED" if task.status == TaskStatus.BLOCKED.value else "TASK_COMPLETED"
                    ),
                    title="Tarefa bloqueada" if task.status == TaskStatus.BLOCKED.value else "Tarefa concluída",
                    message=f"A tarefa \"{task.title}\" agora está {task.status}.",
                    entity_type="TASK",
                    entity_id=task.id,
                    idempotency_key=f"status:{task.id}:{task.status}:v{task.version}",
                )

        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task.id,
            action="TASK_UPDATED",
            metadata_json={"title": task.title, "status": task.status, "version": task.version},
        )
        return await self.get_task(task.id)

    async def move_task(
        self,
        task_id: UUID,
        payload: TaskMoveRequest,
        actor_id: UUID,
        actor_role: str,
    ) -> TaskResponse:
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")

        if payload.expected_version is not None and payload.expected_version != task.version:
            raise ConflictError(
                code="VERSION_CONFLICT",
                message="Task was moved or edited by another user. Board refreshed.",
            )

        old_status = task.status
        approval_event: str | None = None
        target_status = payload.status
        if payload.status.value != old_status:
            await self._check_dependency_block(
                task, payload.status, payload.override_blocked, actor_role, actor_id
            )
            target_status, approval_event = self._route_approval(task, payload.status, actor_id, actor_role)

        target_col = await self.repo.list_column_tasks(target_status.value)
        target_col = [t for t in target_col if t.id != task.id]
        insert_idx = max(0, min(payload.position, len(target_col)))
        target_col.insert(insert_idx, task)

        task.status = target_status.value
        if target_status == TaskStatus.DONE:
            if task.completed_at is None:
                task.completed_at = datetime.now(UTC)
        else:
            task.completed_at = None

        for idx, col_task in enumerate(target_col):
            col_task.position = idx

        if old_status != target_status.value:
            old_col = await self.repo.list_column_tasks(old_status)
            for idx, col_task in enumerate(t for t in old_col if t.id != task.id):
                col_task.position = idx

        task.version += 1
        await self.session.flush()
        if old_status != target_status.value:
            await self.reminders.sync_task_reminders(task)
            if target_status == TaskStatus.DONE:
                await self._spawn_next_occurrence(task, actor_id)
        if approval_event:
            await self._after_approval_event(task, approval_event, actor_id)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task.id,
            action="TASK_MOVED",
            metadata_json={
                "from_status": old_status,
                "to_status": target_status.value,
                "position": insert_idx,
            },
        )
        return await self.get_task(task.id)

    async def set_participants(
        self, task_id: UUID, participant_ids: list[UUID], actor_id: UUID
    ) -> TaskResponse:
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        for uid in participant_ids:
            await self._validate_org_user(uid)
        await self.repo.set_participants(task_id, participant_ids)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_PARTICIPANTS_UPDATED",
            metadata_json={"count": len(participant_ids)},
        )
        return await self.get_task(task_id)

    async def delete_task(self, task_id: UUID, actor_id: UUID, actor_role: str) -> None:
        task = await self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")

        is_admin = actor_role in (MembershipRole.OWNER.value, MembershipRole.ADMIN.value)
        if not is_admin and task.created_by != actor_id:
            raise ForbiddenError(
                code="INSUFFICIENT_PERMISSIONS",
                message="Only admins or the task creator can delete this task.",
            )

        await self.repo.delete_task(task)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_DELETED",
            metadata_json={"title": task.title},
        )

    # --- Checklists ---
    async def list_checklist(self, task_id: UUID) -> list[ChecklistItemResponse]:
        if await self.repo.get_by_id(task_id) is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        items = await self.repo.list_checklists(task_id)
        return [ChecklistItemResponse.model_validate(i) for i in items]

    async def add_checklist_item(
        self, task_id: UUID, payload: ChecklistItemCreate, actor_id: UUID
    ) -> ChecklistItemResponse:
        if await self.repo.get_by_id(task_id) is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        await self._validate_org_user(payload.assignee_id)
        existing = await self.repo.list_checklists(task_id)
        next_pos = (existing[-1].position + 1) if existing else 0
        item = TaskChecklist(
            organization_id=self.organization_id,
            task_id=task_id,
            title=payload.title.strip(),
            position=next_pos,
            assignee_id=payload.assignee_id,
            due_date=payload.due_date,
            is_required=payload.is_required,
        )
        self.session.add(item)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="CHECKLIST_ITEM_ADDED",
            metadata_json={"title": item.title},
        )
        return ChecklistItemResponse.model_validate(item)

    async def update_checklist_item(
        self,
        task_id: UUID,
        item_id: UUID,
        payload: ChecklistItemUpdate,
        actor_id: UUID,
    ) -> ChecklistItemResponse:
        item = await self.repo.get_checklist_item(task_id, item_id)
        if item is None:
            raise NotFoundError(code="CHECKLIST_ITEM_NOT_FOUND", message="Checklist item not found.")

        if payload.title is not None:
            item.title = payload.title.strip()
        if payload.clear_assignee:
            item.assignee_id = None
        elif payload.assignee_id is not None:
            await self._validate_org_user(payload.assignee_id)
            item.assignee_id = payload.assignee_id
        if payload.clear_due_date:
            item.due_date = None
        elif payload.due_date is not None:
            item.due_date = payload.due_date
        if payload.is_required is not None:
            item.is_required = payload.is_required
        toggled = payload.is_completed is not None and payload.is_completed != item.is_completed
        if payload.is_completed is not None:
            item.is_completed = payload.is_completed
            item.completed_at = datetime.now(UTC) if payload.is_completed else None

        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action=(
                ("CHECKLIST_ITEM_COMPLETED" if item.is_completed else "CHECKLIST_ITEM_REOPENED")
                if toggled
                else "CHECKLIST_ITEM_UPDATED"
            ),
            metadata_json={"title": item.title, "is_completed": item.is_completed},
        )
        return ChecklistItemResponse.model_validate(item)

    async def reorder_checklist(
        self, task_id: UUID, item_ids: list[UUID]
    ) -> list[ChecklistItemResponse]:
        items = await self.repo.list_checklists(task_id)
        by_id = {i.id: i for i in items}
        pos = 0
        for iid in item_ids:
            if iid in by_id:
                by_id[iid].position = pos
                pos += 1
        for i in items:
            if i.id not in item_ids:
                i.position = pos
                pos += 1
        await self.session.flush()
        return await self.list_checklist(task_id)

    async def delete_checklist_item(self, task_id: UUID, item_id: UUID, actor_id: UUID) -> None:
        item = await self.repo.get_checklist_item(task_id, item_id)
        if item is None:
            raise NotFoundError(code="CHECKLIST_ITEM_NOT_FOUND", message="Checklist item not found.")
        title = item.title
        await self.session.delete(item)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="CHECKLIST_ITEM_REMOVED",
            metadata_json={"title": title},
        )

    # --- Dependencies ---
    async def list_dependencies(self, task_id: UUID) -> TaskDependenciesResponse:
        if await self.repo.get_by_id(task_id) is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        all_deps = await self.repo.list_all_dependencies_for_org()
        all_tasks = await self.repo.list_all_for_org()
        tasks_map = {t.id: t for t in all_tasks}
        now = datetime.now(UTC)

        blocked_by: list[TaskDependencyNode] = []
        blocking: list[TaskDependencyNode] = []

        for dep in all_deps:
            if dep.task_id == task_id and dep.depends_on_task_id in tasks_map:
                up = tasks_map[dep.depends_on_task_id]
                st = TaskStatus(up.status)
                dl = TaskDeadlineService.evaluate(up.due_at, st, now)
                blocked_by.append(
                    TaskDependencyNode(
                        dependency_id=dep.id,
                        task_id=up.id,
                        title=up.title,
                        status=st,
                        deadline_state=dl.state,
                        is_resolved=st == TaskStatus.DONE,
                    )
                )
            elif dep.depends_on_task_id == task_id and dep.task_id in tasks_map:
                down = tasks_map[dep.task_id]
                st = TaskStatus(down.status)
                dl = TaskDeadlineService.evaluate(down.due_at, st, now)
                blocking.append(
                    TaskDependencyNode(
                        dependency_id=dep.id,
                        task_id=down.id,
                        title=down.title,
                        status=st,
                        deadline_state=dl.state,
                        is_resolved=st == TaskStatus.DONE,
                    )
                )

        return TaskDependenciesResponse(blocked_by=blocked_by, blocking=blocking)

    async def add_dependency(
        self, task_id: UUID, depends_on_task_id: UUID, actor_id: UUID
    ) -> TaskDependenciesResponse:
        if task_id == depends_on_task_id:
            raise PulseError(
                code="SELF_DEPENDENCY_NOT_ALLOWED",
                message="A task cannot depend on itself.",
                status_code=422,
            )

        task = await self.repo.get_by_id(task_id)
        upstream = await self.repo.get_by_id(depends_on_task_id)
        if task is None or upstream is None:
            raise NotFoundError(
                code="TASK_NOT_FOUND",
                message="Both tasks must exist in the current organization.",
            )

        if await self.repo.get_dependency(task_id, depends_on_task_id) is not None:
            raise ConflictError(
                code="DEPENDENCY_ALREADY_EXISTS",
                message="This dependency already exists.",
            )

        # Cycle detection: check if `task_id` is reachable from `depends_on_task_id`
        all_deps = await self.repo.list_all_dependencies_for_org()
        adj: dict[UUID, list[UUID]] = {}
        for dep in all_deps:
            adj.setdefault(dep.task_id, []).append(dep.depends_on_task_id)

        stack = [depends_on_task_id]
        visited: set[UUID] = set()
        while stack:
            current = stack.pop()
            if current == task_id:
                raise ConflictError(
                    code="DEPENDENCY_CYCLE_DETECTED",
                    message="Adding this dependency would create a circular dependency.",
                )
            if current in visited:
                continue
            visited.add(current)
            stack.extend(adj.get(current, []))

        self.session.add(
            TaskDependency(
                organization_id=self.organization_id,
                task_id=task_id,
                depends_on_task_id=depends_on_task_id,
            )
        )
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="DEPENDENCY_ADDED",
            metadata_json={"depends_on_title": upstream.title},
        )
        return await self.list_dependencies(task_id)

    async def remove_dependency(self, task_id: UUID, dependency_id: UUID, actor_id: UUID) -> None:
        dep = await self.repo.get_dependency_by_id(dependency_id)
        if dep is None or dep.task_id != task_id:
            raise NotFoundError(code="DEPENDENCY_NOT_FOUND", message="Dependency not found.")
        await self.session.delete(dep)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="DEPENDENCY_REMOVED",
            metadata_json={"depends_on_task_id": str(dep.depends_on_task_id)},
        )

    # --- Comments ---
    async def list_comments(self, task_id: UUID) -> list[TaskCommentResponse]:
        if await self.repo.get_by_id(task_id) is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        rows = await self.repo.list_comments(task_id)
        return [
            TaskCommentResponse(
                id=c.id,
                task_id=c.task_id,
                author_id=c.author_id,
                author_name=author_name,
                content=c.content,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c, author_name in rows
        ]

    async def add_comment(
        self, task_id: UUID, payload: TaskCommentCreate, actor_id: UUID
    ) -> TaskCommentResponse:
        if await self.repo.get_by_id(task_id) is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        comment = TaskComment(
            organization_id=self.organization_id,
            task_id=task_id,
            author_id=actor_id,
            content=payload.content.strip(),
        )
        self.session.add(comment)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="COMMENT_ADDED",
            metadata_json={"comment_id": str(comment.id)},
        )
        comments = await self.list_comments(task_id)
        return next(c for c in comments if c.id == comment.id)

    async def update_comment(
        self,
        task_id: UUID,
        comment_id: UUID,
        payload: TaskCommentUpdate,
        actor_id: UUID,
    ) -> TaskCommentResponse:
        comment = await self.repo.get_comment(task_id, comment_id)
        if comment is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Comment not found.")
        if comment.author_id != actor_id:
            raise ForbiddenError(
                code="INSUFFICIENT_PERMISSIONS",
                message="You can only edit your own comments.",
            )
        comment.content = payload.content.strip()
        await self.session.flush()
        comments = await self.list_comments(task_id)
        return next(c for c in comments if c.id == comment.id)

    async def delete_comment(
        self,
        task_id: UUID,
        comment_id: UUID,
        actor_id: UUID,
        actor_role: str,
    ) -> None:
        comment = await self.repo.get_comment(task_id, comment_id)
        if comment is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Comment not found.")
        is_admin = actor_role in (MembershipRole.OWNER.value, MembershipRole.ADMIN.value)
        if comment.author_id != actor_id and not is_admin:
            raise ForbiddenError(
                code="INSUFFICIENT_PERMISSIONS",
                message="You can only delete your own comments.",
            )
        await self.session.delete(comment)
        await self.session.flush()

    # --- Activities ---
    async def list_activities(self, task_id: UUID) -> list[TaskActivityResponse]:
        if await self.repo.get_by_id(task_id) is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        rows = await self.repo.list_task_activities(task_id)
        return [
            TaskActivityResponse(
                id=log.id,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                action=log.action,
                actor_id=log.actor_id,
                actor_name=actor_name,
                metadata_json=log.metadata_json,
                created_at=log.created_at,
            )
            for log, actor_name in rows
        ]
