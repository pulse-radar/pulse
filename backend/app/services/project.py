from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.project import Project
from app.repositories.audit import ActivityLogRepository
from app.repositories.project import ProjectRepository
from app.schemas.project import (
    ProjectCreate,
    ProjectIndicators,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
)


class ProjectService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id
        self.repo = ProjectRepository(session, organization_id)
        self.audit = ActivityLogRepository(session, organization_id)

    async def _enrich_many(self, projects: list[Project]) -> list[ProjectResponse]:
        if not projects:
            return []
        project_ids = [p.id for p in projects]
        now = datetime.now(UTC)
        teams_map = await self.repo.get_teams_map(project_ids)
        indicators_map = await self.repo.get_indicators_map(project_ids, now=now)
        empty_ind = ProjectIndicators(
            total_tasks=0,
            completed_tasks=0,
            open_tasks=0,
            overdue_tasks=0,
            at_risk_tasks=0,
            progress_percent=0,
        )
        results: list[ProjectResponse] = []
        for p in projects:
            resp = ProjectResponse.model_validate(p)
            resp.teams = teams_map.get(p.id, [])
            resp.indicators = indicators_map.get(p.id, empty_ind)
            results.append(resp)
        return results

    async def list_projects(self, limit: int = 50, offset: int = 0) -> ProjectListResponse:
        items, total = await self.repo.list_paginated(limit=limit, offset=offset)
        enriched = await self._enrich_many(items)
        return ProjectListResponse(
            items=enriched,
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_project(self, project_id: UUID) -> ProjectResponse:
        project = await self.repo.get_by_id(project_id)
        if project is None:
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Project not found.")
        enriched = await self._enrich_many([project])
        return enriched[0]

    async def create_project(self, payload: ProjectCreate, actor_id: UUID) -> ProjectResponse:
        project = Project(
            organization_id=self.organization_id,
            name=payload.name.strip(),
            description=payload.description.strip() if payload.description else None,
            color=payload.color,
            status=payload.status,
            start_at=payload.start_at,
            due_at=payload.due_at,
            created_by=actor_id,
        )
        await self.repo.create(project)
        if payload.team_ids:
            await self.repo.set_teams(project.id, payload.team_ids)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="PROJECT",
            entity_id=project.id,
            action="PROJECT_CREATED",
            metadata_json={"name": project.name},
        )
        enriched = await self._enrich_many([project])
        return enriched[0]

    async def update_project(
        self, project_id: UUID, payload: ProjectUpdate, actor_id: UUID
    ) -> ProjectResponse:
        project = await self.repo.get_by_id(project_id)
        if project is None:
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Project not found.")

        data = payload.model_dump(exclude_unset=True)
        team_ids = data.pop("team_ids", None)

        if "name" in data and data["name"] is not None:
            project.name = data["name"].strip()
        if "description" in data:
            project.description = data["description"].strip() if data["description"] else None
        if "color" in data and data["color"] is not None:
            project.color = data["color"]
        if "status" in data and data["status"] is not None:
            project.status = data["status"]
        if "start_at" in data:
            project.start_at = data["start_at"]
        if "due_at" in data:
            project.due_at = data["due_at"]

        await self.session.flush()
        if team_ids is not None:
            await self.repo.set_teams(project.id, team_ids)

        await self.audit.record(
            actor_id=actor_id,
            entity_type="PROJECT",
            entity_id=project.id,
            action="PROJECT_UPDATED",
            metadata_json={"name": project.name},
        )
        enriched = await self._enrich_many([project])
        return enriched[0]

