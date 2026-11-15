from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.team import TeamCreate, TeamMemberAdd, TeamResponse, TeamUpdate
from app.services.team import TeamService

router = APIRouter(prefix="/teams", tags=["teams"])

MANAGE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("", response_model=list[TeamResponse])
async def list_teams(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[TeamResponse]:
    return await TeamService(session, auth.organization.id).list_teams()


@router.post("", response_model=TeamResponse, status_code=status.HTTP_201_CREATED)
async def create_team(
    payload: TeamCreate,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TeamResponse:
    return await TeamService(session, auth.organization.id).create_team(
        payload=payload,
        actor_id=auth.user.id,
    )


@router.patch("/{team_id}", response_model=TeamResponse)
async def update_team(
    team_id: UUID,
    payload: TeamUpdate,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TeamResponse:
    return await TeamService(session, auth.organization.id).update_team(
        team_id=team_id,
        payload=payload,
    )


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(
    team_id: UUID,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await TeamService(session, auth.organization.id).delete_team(team_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{team_id}/members", response_model=TeamResponse)
async def add_team_member(
    team_id: UUID,
    payload: TeamMemberAdd,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TeamResponse:
    return await TeamService(session, auth.organization.id).add_member(
        team_id=team_id,
        payload=payload,
        actor_id=auth.user.id,
    )


@router.delete("/{team_id}/members/{user_id}", response_model=TeamResponse)
async def remove_team_member(
    team_id: UUID,
    user_id: UUID,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TeamResponse:
    return await TeamService(session, auth.organization.id).remove_member(
        team_id=team_id,
        user_id=user_id,
        actor_id=auth.user.id,
    )

