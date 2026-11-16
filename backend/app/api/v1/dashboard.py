from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard import DashboardService
from app.services.team_workload import TeamWorkloadResponse, TeamWorkloadService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> DashboardSummaryResponse:
    return await DashboardService(session, auth.organization.id).get_summary()



@router.get("/team", response_model=TeamWorkloadResponse)
async def get_team_workload(
    team_id: UUID | None = None,
    auth: AuthContext = Depends(require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)),
    session: AsyncSession = Depends(get_db_session),
) -> TeamWorkloadResponse:
    """Manager panel: workload, delays and punctuality per person (admins only)."""
    return await TeamWorkloadService(session, auth.organization.id).compute(team_id=team_id)
