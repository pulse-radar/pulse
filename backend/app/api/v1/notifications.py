from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.notification import (
    NotificationListResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
    UnreadCountResponse,
    WorkerStatusResponse,
)
from app.services.notifications import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    type_filter: str | None = Query(default=None, alias="type"),
    unread_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationListResponse:
    return await NotificationService(session, auth.organization.id).list_notifications(
        user_id=auth.user.id,
        type_filter=type_filter,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def get_unread_count(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> UnreadCountResponse:
    count = await NotificationService(session, auth.organization.id).unread_count(auth.user.id)
    return UnreadCountResponse(unread_count=count)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    return await NotificationService(session, auth.organization.id).mark_read(
        notification_id=notification_id,
        user_id=auth.user.id,
    )


@router.post("/read-all", response_model=UnreadCountResponse)
async def mark_all_notifications_read(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> UnreadCountResponse:
    await NotificationService(session, auth.organization.id).mark_all_read(auth.user.id)
    return UnreadCountResponse(unread_count=0)


@router.get("/preferences", response_model=NotificationPreferenceResponse)
async def get_notification_preferences(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationPreferenceResponse:
    return await NotificationService(session, auth.organization.id).get_preferences(auth.user.id)


@router.put("/preferences", response_model=NotificationPreferenceResponse)
async def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationPreferenceResponse:
    return await NotificationService(session, auth.organization.id).update_preferences(
        user_id=auth.user.id,
        payload=payload,
    )


@router.get("/worker-status", response_model=WorkerStatusResponse)
async def get_worker_status(
    auth: AuthContext = Depends(require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)),
    session: AsyncSession = Depends(get_db_session),
) -> WorkerStatusResponse:
    return await NotificationService(session, auth.organization.id).get_processing_status()

