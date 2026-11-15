from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.project import ProjectCreate, ProjectListResponse, ProjectResponse, ProjectUpdate
from app.services.project import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])

PROJECT_MANAGE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> ProjectListResponse:
    return await ProjectService(session, auth.organization.id).list_projects(
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    auth: AuthContext = Depends(require_roles(*PROJECT_MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> ProjectResponse:
    return await ProjectService(session, auth.organization.id).create_project(
        payload=payload,
        actor_id=auth.user.id,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> ProjectResponse:
    return await ProjectService(session, auth.organization.id).get_project(project_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    auth: AuthContext = Depends(require_roles(*PROJECT_MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> ProjectResponse:
    return await ProjectService(session, auth.organization.id).update_project(
        project_id=project_id,
        payload=payload,
        actor_id=auth.user.id,
    )

