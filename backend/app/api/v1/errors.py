"""Error log: the browser reports what broke; owners/admins see and resolve it."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, bearer_scheme, get_current_auth, require_roles
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import PulseError
from app.domain.enums import MembershipRole
from app.services.app_errors import AppErrorOut, AppErrorService, ClientErrorReport, allow_report

router = APIRouter(prefix="/errors", tags=["errors"])
managers = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


async def _optional_auth(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthContext | None:
    try:
        return await get_current_auth(request, credentials, session)
    except PulseError:
        return None  # errors on the login page are reported too


@router.post("", status_code=204)
async def report_client_error(
    payload: ClientErrorReport,
    request: Request,
    auth: AuthContext | None = Depends(_optional_auth),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    client = request.client.host if request.client else "?"
    key = str(auth.user.id) if auth else client
    if allow_report(key):
        await AppErrorService(session).record(
            source="frontend",
            message=payload.message,
            stack=payload.stack,
            url=payload.url,
            user_agent=request.headers.get("user-agent"),
            release=payload.release,
            organization_id=auth.organization.id if auth else None,
            user_id=auth.user.id if auth else None,
        )
    return Response(status_code=204)


@router.get("", response_model=list[AppErrorOut])
async def list_errors(
    include_resolved: bool = False,
    auth: AuthContext = Depends(managers),
    session: AsyncSession = Depends(get_db_session),
) -> list[AppErrorOut]:
    return await AppErrorService(session).list(
        auth.organization.id,
        platform_admin=get_settings().is_platform_admin(auth.user.email),
        include_resolved=include_resolved,
    )


@router.post("/{error_id}/resolve", response_model=AppErrorOut)
async def resolve_error(
    error_id: UUID, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> AppErrorOut:
    return await AppErrorService(session).resolve(
        error_id, auth.organization.id, platform_admin=get_settings().is_platform_admin(auth.user.email)
    )
