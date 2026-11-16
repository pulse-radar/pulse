"""Manager approval: tasks waiting for approval, approve / send back."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.task import ApprovalDecision, TaskResponse
from app.services.task import TaskService

router = APIRouter(prefix="/approvals", tags=["approvals"])
managers = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("/pending", response_model=list[TaskResponse])
async def pending_approvals(
    auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> list[TaskResponse]:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_pending_approvals()


@router.post("/{task_id}", response_model=TaskResponse)
async def decide(
    task_id: UUID,
    payload: ApprovalDecision,
    auth: AuthContext = Depends(managers),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).decide_approval(
        task_id, payload.approve, payload.note, auth.user.id, auth.role
    )
