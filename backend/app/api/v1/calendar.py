from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import NotFoundError
from app.models.organization import Membership
from app.services import calendar_feed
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



class CalendarLinkStatus(BaseModel):
    active: bool
    created_at: datetime | None = None
    url: str | None = None  # only right after it is created


async def _membership(session: AsyncSession, auth: AuthContext) -> Membership:
    m = await session.scalar(
        select(Membership).where(Membership.user_id == auth.user.id, Membership.organization_id == auth.organization.id)
    )
    if m is None:  # pragma: no cover - auth already checked it
        raise NotFoundError()
    return m


@router.get("/link", response_model=CalendarLinkStatus)
async def calendar_link_status(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> CalendarLinkStatus:
    m = await _membership(session, auth)
    return CalendarLinkStatus(active=m.calendar_token_hash is not None, created_at=m.calendar_token_created_at)


@router.post("/link", response_model=CalendarLinkStatus)
async def create_calendar_link(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> CalendarLinkStatus:
    """New private link (the previous one stops working). The URL is shown only now."""
    m = await _membership(session, auth)
    token = await calendar_feed.create_link(session, m)
    return CalendarLinkStatus(
        active=True, created_at=m.calendar_token_created_at, url=calendar_feed.feed_url(get_settings().frontend_url, token)
    )


@router.delete("/link", status_code=204)
async def revoke_calendar_link(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> Response:
    await calendar_feed.revoke_link(session, await _membership(session, auth))
    return Response(status_code=204)


@router.get("/feed/{token}.ics", include_in_schema=False)
async def calendar_feed_ics(token: str, session: AsyncSession = Depends(get_db_session)) -> Response:
    """Public (secret link): read by Google Agenda / Outlook / iPhone without login."""
    body = await calendar_feed.build_feed(session, token[:100], get_settings().frontend_url)
    if body is None:
        return Response(status_code=404, content="Link de agenda inválido ou desativado.", media_type="text/plain; charset=utf-8")
    return Response(
        content=body.encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="pulse.ics"', "Cache-Control": "private, max-age=900"},
    )
