"""Audit trail (owners/admins)."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.services.audit_log import AuditLogService, AuditPage, Category

router = APIRouter(prefix="/audit", tags=["audit"])
managers = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("", response_model=AuditPage)
async def list_audit(
    category: Category | None = None,
    actor_id: UUID | None = None,
    entity_id: UUID | None = None,
    since: date | None = None,
    until: date | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(managers),
    session: AsyncSession = Depends(get_db_session),
) -> AuditPage:
    return await AuditLogService(session, auth.organization.id, auth.user.timezone).list(
        category=category, actor_id=actor_id, entity_id=entity_id, since=since, until=until, limit=limit, offset=offset
    )


@router.get("/export.csv")
async def export_audit(
    category: Category | None = None,
    actor_id: UUID | None = None,
    since: date | None = None,
    until: date | None = None,
    auth: AuthContext = Depends(managers),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    body = await AuditLogService(session, auth.organization.id, auth.user.timezone).export_csv(
        category=category, actor_id=actor_id, since=since, until=until
    )
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pulse-auditoria.csv"'},
    )
