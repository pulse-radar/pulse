from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import TaskDeadlineService
from app.domain.enums import DeadlineState, TaskStatus
from app.models.project import Project, ProjectTeam
from app.models.task import Task
from app.models.team import Team
from app.repositories.base import TenantRepository
from app.schemas.project import ProjectIndicators, ProjectTeamSummary


class ProjectRepository(TenantRepository[Project]):
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        super().__init__(session, Project, organization_id)

    async def list_paginated(self, limit: int = 50, offset: int = 0) -> tuple[list[Project], int]:
        count_res = await self.session.execute(
            select(func.count(Project.id)).where(Project.organization_id == self.organization_id)
        )
        total = int(count_res.scalar_one())

        rows_res = await self.session.execute(
            select(Project)
            .where(Project.organization_id == self.organization_id)
            .order_by(Project.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows_res.scalars().all()), total

    async def create(self, project: Project) -> Project:
        self.session.add(project)
        await self.session.flush()
        return project

    async def set_teams(self, project_id: UUID, team_ids: list[UUID]) -> None:
        await self.session.execute(
            delete(ProjectTeam).where(
                ProjectTeam.organization_id == self.organization_id,
                ProjectTeam.project_id == project_id,
            )
        )
        if not team_ids:
            await self.session.flush()
            return
        unique_ids = list(dict.fromkeys(team_ids))
        valid_res = await self.session.execute(
            select(Team.id).where(
                Team.organization_id == self.organization_id,
                Team.id.in_(unique_ids),
            )
        )
        valid_ids = {row[0] for row in valid_res.all()}
        for tid in unique_ids:
            if tid in valid_ids:
                self.session.add(
                    ProjectTeam(
                        organization_id=self.organization_id,
                        project_id=project_id,
                        team_id=tid,
                    )
                )
        await self.session.flush()

    async def get_teams_map(self, project_ids: list[UUID]) -> dict[UUID, list[ProjectTeamSummary]]:
        if not project_ids:
            return {}
        res = await self.session.execute(
            select(ProjectTeam.project_id, Team.id, Team.name)
            .join(Team, Team.id == ProjectTeam.team_id)
            .where(
                ProjectTeam.organization_id == self.organization_id,
                ProjectTeam.project_id.in_(project_ids),
            )
            .order_by(Team.name.asc())
        )
        mapping: dict[UUID, list[ProjectTeamSummary]] = {pid: [] for pid in project_ids}
        for project_id, team_id, team_name in res.all():
            mapping.setdefault(project_id, []).append(ProjectTeamSummary(id=team_id, name=team_name))
        return mapping

    async def get_indicators_map(
        self, project_ids: list[UUID], now: datetime
    ) -> dict[UUID, ProjectIndicators]:
        if not project_ids:
            return {}
        res = await self.session.execute(
            select(Task.project_id, Task.status, Task.due_at, Task.completed_at, Task.due_has_time).where(
                Task.organization_id == self.organization_id,
                Task.project_id.in_(project_ids),
            )
        )
        counts: dict[UUID, dict[str, int]] = {
            pid: {"total": 0, "completed": 0, "open": 0, "overdue": 0, "at_risk": 0}
            for pid in project_ids
        }
        for project_id, status, due_at, completed_at, due_has_time in res.all():
            if project_id is None:
                continue
            bucket = counts[project_id]
            bucket["total"] += 1
            if status == TaskStatus.DONE:
                bucket["completed"] += 1
            else:
                bucket["open"] += 1
                status_enum = TaskStatus(status)
                dl = TaskDeadlineService.evaluate(
                    due_at=due_at, status=status_enum, now=now, due_has_time=bool(due_has_time)
                ).state
                if dl == DeadlineState.OVERDUE:
                    bucket["overdue"] += 1
                if status_enum == TaskStatus.BLOCKED or dl in (
                    DeadlineState.OVERDUE,
                    DeadlineState.TODAY,
                    DeadlineState.TOMORROW,
                ):
                    bucket["at_risk"] += 1

        result: dict[UUID, ProjectIndicators] = {}
        for pid, c in counts.items():
            total = c["total"]
            completed = c["completed"]
            progress = round((completed / total) * 100) if total > 0 else 0
            result[pid] = ProjectIndicators(
                total_tasks=total,
                completed_tasks=completed,
                open_tasks=c["open"],
                overdue_tasks=c["overdue"],
                at_risk_tasks=c["at_risk"],
                progress_percent=progress,
            )
        return result

