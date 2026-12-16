"""Automatic capture settings (per person, per workspace)."""

import logging
from urllib.parse import urlencode

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ACCESS_COOKIE_NAME, AuthContext, get_current_auth
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import PulseError
from app.core.security import decode_token
from app.services.capture.service import CaptureService, CaptureSettingsIn, CaptureStatus, read_state

logger = logging.getLogger("pulse.capture.api")

router = APIRouter(prefix="/capture", tags=["capture"])


class ConnectOut(BaseModel):
    url: str


def _svc(auth: AuthContext, session: AsyncSession) -> CaptureService:
    return CaptureService(session, auth.organization.id, auth.user.id, auth.role)


@router.get("", response_model=CaptureStatus)
async def capture_status(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> CaptureStatus:
    return await _svc(auth, session).status()


@router.post("/google/connect", response_model=ConnectOut)
async def google_connect(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> ConnectOut:
    return ConnectOut(url=_svc(auth, session).connect_url(auth.user.email))


def _browser_matches_state(request: Request, state: str) -> bool:
    """The browser finishing the consent must be the PULSE user who started it.

    Without this, someone could send their own "connect" link to a victim and receive the
    victim's e-mails as tasks. The callback is served through the frontend domain (Worker
    proxy), so the HttpOnly session cookie is present.
    """
    raw = request.cookies.get(ACCESS_COOKIE_NAME)
    if not raw:
        return False
    try:
        claims = decode_token(raw)
        user_id, org_id = read_state(state, get_settings())
    except (jwt.PyJWTError, PulseError):
        return False
    return claims.get("type") == "access" and claims.get("sub") == str(user_id) and claims.get("org_id") == str(org_id)


@router.get("/google/callback", include_in_schema=False)
async def google_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    """Google sends the browser back here; `state` is signed and bound to the logged-in user."""
    front = get_settings().frontend_url.rstrip("/")
    if error or not code or not state:
        return RedirectResponse(f"{front}/profile?{urlencode({'captura': 'cancelada'})}", status_code=302)
    if not _browser_matches_state(request, state):
        reason = "Sua sessão no PULSE não foi encontrada neste navegador. Entre no PULSE e clique em Conectar de novo."
        return RedirectResponse(f"{front}/profile?{urlencode({'captura': 'erro', 'motivo': reason})}", 302)
    try:
        await CaptureService.complete_oauth(session, code, state)
        await session.commit()
    except PulseError as exc:
        await session.rollback()
        return RedirectResponse(f"{front}/profile?{urlencode({'captura': 'erro', 'motivo': exc.message})}", 302)
    return RedirectResponse(f"{front}/profile?captura=conectada#captura", status_code=302)


@router.put("/settings", response_model=CaptureStatus)
async def update_capture_settings(
    payload: CaptureSettingsIn,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> CaptureStatus:
    svc = _svc(auth, session)
    await svc.update(payload)
    return await svc.status()


@router.post("/sync", response_model=CaptureStatus)
async def sync_now(
    background: BackgroundTasks,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> CaptureStatus:
    from app.services.capture.sync import sync_connection

    svc = _svc(auth, session)
    conn = await svc.connection()
    if conn is not None:
        result = await sync_connection(session, conn)
        await session.commit()
        if any(isinstance(v, int) and v > 0 for v in result.values()) and get_settings().import_inline_processing:
            from app.workers.tick import kick_imports

            background.add_task(kick_imports)
    return await svc.status()


@router.delete("/google", status_code=204)
async def google_disconnect(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> None:
    await _svc(auth, session).disconnect()


@router.post("/meetings/link", response_model=CaptureStatus)
async def create_meeting_link(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> CaptureStatus:
    svc = _svc(auth, session)
    url = await svc.create_meeting_link()
    return await svc.status(meeting_url=url)


@router.delete("/meetings/link", status_code=204)
async def revoke_meeting_link(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> None:
    await _svc(auth, session).revoke_meeting_link()
