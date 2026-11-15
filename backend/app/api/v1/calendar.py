from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.database import get_db_session
from app.domain.enums import TaskPriority, TaskStatus
from app.schemas.notification import OperationalDigestResponse
from app.schemas.task import TaskResponse
from app.services.calendar import CalendarService
from app.services.notifications import NotificationService

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/events", response_model=list[TaskResponse])
async def list_calendar_events(
    start: datetime = Query(...),
    end: datetime = Query(...),
    project_id: UUID | None = Query(default=None),
    team_id: UUID | None = Query(default=None),
    assignee_id: UUID | None = Query(default=None),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    include_overdue: bool = Query(default=True),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[TaskResponse]:
    return await CalendarService(
        session, auth.organization.id, timezone_name=auth.user.timezone
    ).list_events(
        start=start,
        end=end,
        project_id=project_id,
        team_id=team_id,
        assignee_id=assignee_id,
        status=status_filter,
        priority=priority,
        include_overdue=include_overdue,
    )


@router.get("/digest", response_model=OperationalDigestResponse)
async def get_operational_digest(
    period: str = Query(default="daily", pattern="^(daily|weekly)$"),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> OperationalDigestResponse:
    return await NotificationService(session, auth.organization.id).get_operational_digest(
        user_id=auth.user.id,
        period=period,
    )

