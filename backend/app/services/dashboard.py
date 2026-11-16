from collections import Counter
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import DEFAULT_TIMEZONE, resolve_zoneinfo
from app.domain.enums import DeadlineState, RiskLevel, TaskPriority, TaskStatus
from app.models.organization import Organization
from app.repositories.audit import ActivityLogRepository
from app.repositories.project import ProjectRepository
from app.repositories.task import TaskRepository
from app.schemas.dashboard import (
    ActivityItem,
    DashboardCounts,
    DashboardSummaryResponse,
    ProjectHealthSummary,
    StatusDistributionItem,
)
from app.services.task import enrich_task


class DashboardService:
    """Computes the operational radar summary for the authenticated organization."""

    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id
        self.tasks_repo = TaskRepository(session, organization_id)
        self.projects_repo = ProjectRepository(session, organization_id)
        self.audit_repo = ActivityLogRepository(session, organization_id)

    async def get_summary(self) -> DashboardSummaryResponse:
        raw_tasks = await self.tasks_repo.list_all_for_org()
        projects, _ = await self.projects_repo.list_paginated(limit=50, offset=0)

        task_ids = [t.id for t in raw_tasks]
        projects_map = {p.id: p for p in projects}
        assignees_map = await self.tasks_repo.get_primary_assignees_map(task_ids)
        now = datetime.now(UTC)

        enriched = [enrich_task(t, projects_map, assignees_map, now=now) for t in raw_tasks]

        status_counter: Counter[TaskStatus] = Counter()
        overdue_tasks = []
        today_tasks = []
        upcoming_tasks = []
        priority_tasks = []

        tomorrow_count = 0
        next_7_days_count = 0
        at_risk_count = 0
        total_open = 0
        completed_total = 0

        project_open_counts: Counter[UUID] = Counter()
        project_overdue_counts: Counter[UUID] = Counter()

        org_tz = resolve_zoneinfo(
            await self.session.scalar(select(Organization.default_timezone).where(Organization.id == self.organization_id))
            or DEFAULT_TIMEZONE
        )
        today_local = now.astimezone(org_tz).date()
        completed_today = 0
        for item in enriched:
            status_counter[item.status] += 1
            if item.status == TaskStatus.DONE:
                completed_total += 1
                if item.completed_at and item.completed_at.astimezone(org_tz).date() == today_local:
                    completed_today += 1
                continue
            if item.status == TaskStatus.CANCELLED:
                continue

            total_open += 1
            if item.project_id:
                project_open_counts[item.project_id] += 1

            if item.deadline_state == DeadlineState.OVERDUE:
                overdue_tasks.append(item)
                if item.project_id:
                    project_overdue_counts[item.project_id] += 1
            elif item.deadline_state == DeadlineState.TODAY:
                today_tasks.append(item)
            elif item.deadline_state == DeadlineState.TOMORROW:
                tomorrow_count += 1
                next_7_days_count += 1
                upcoming_tasks.append(item)
            elif item.deadline_state in (DeadlineState.UPCOMING, DeadlineState.ATTENTION):
                next_7_days_count += 1
                upcoming_tasks.append(item)

            if item.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
                at_risk_count += 1

            if (
                item.priority in (TaskPriority.URGENT, TaskPriority.HIGH)
                or item.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            ):
                priority_tasks.append(item)

        overdue_tasks.sort(key=lambda x: x.overdue_seconds or 0, reverse=True)
        priority_tasks.sort(key=lambda x: x.risk_score, reverse=True)

        status_distribution = [
            StatusDistributionItem(status=st, count=status_counter.get(st, 0))
            for st in TaskStatus
        ]

        projects_summary = [
            ProjectHealthSummary(
                id=p.id,
                name=p.name,
                color=p.color,
                status=p.status,
                due_at=p.due_at,
                open_tasks=project_open_counts.get(p.id, 0),
                overdue_tasks=project_overdue_counts.get(p.id, 0),
            )
            for p in projects[:8]
        ]

        recent_raw = await self.audit_repo.list_recent(limit=8)
        recent_activities = [
            ActivityItem(
                id=log.id,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                action=log.action,
                actor_name=actor_name,
                metadata_json=log.metadata_json,
                created_at=log.created_at,
            )
            for log, actor_name in recent_raw
        ]

        return DashboardSummaryResponse(
            counts=DashboardCounts(
                today=len(today_tasks),
                overdue=len(overdue_tasks),
                tomorrow=tomorrow_count,
                next_7_days=next_7_days_count,
                at_risk=at_risk_count,
                total_open=total_open,
                completed_total=completed_total,
                in_progress=status_counter.get(TaskStatus.IN_PROGRESS, 0),
                blocked=status_counter.get(TaskStatus.BLOCKED, 0),
                completed_today=completed_today,
            ),
            overdue_tasks=overdue_tasks[:10],
            today_tasks=today_tasks[:10],
            upcoming_tasks=upcoming_tasks[:10],
            priority_tasks=priority_tasks[:10],
            status_distribution=status_distribution,
            projects_summary=projects_summary,
            recent_activities=recent_activities,
        )

