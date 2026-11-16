"""Weekly management report: settings, preview and send now (owners/admins)."""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_roles
from app.core.config import get_settings
from app.core.database import get_db_session
from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import MembershipRole
from app.integrations.email import get_email_sender
from app.integrations.whatsapp.registry import get_whatsapp_gateway
from app.services import weekly_report as svc

router = APIRouter(prefix="/weekly-report", tags=["weekly-report"])
admins = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("/settings", response_model=svc.ReportSettingsOut)
async def get_report_settings(
    auth: AuthContext = Depends(admins), session: AsyncSession = Depends(get_db_session)
) -> svc.ReportSettingsOut:
    return await svc.get_settings_out(session, auth.organization.id)


@router.put("/settings", response_model=svc.ReportSettingsOut)
async def put_report_settings(
    payload: svc.ReportSettingsIn, auth: AuthContext = Depends(admins), session: AsyncSession = Depends(get_db_session)
) -> svc.ReportSettingsOut:
    return await svc.update_settings(session, auth.organization.id, payload)


@router.get("/preview", response_class=HTMLResponse)
async def preview_report(auth: AuthContext = Depends(admins), session: AsyncSession = Depends(get_db_session)) -> HTMLResponse:
    report = await svc.build_report(session, auth.organization.id)
    tz = resolve_zoneinfo(auth.organization.default_timezone)
    _subject, html, _text = svc.render_email(report, get_settings().frontend_url, tz)
    return HTMLResponse(html, headers={"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@router.post("/send-now")
async def send_report_now(auth: AuthContext = Depends(admins), session: AsyncSession = Depends(get_db_session)) -> dict:
    settings_out = await svc.get_settings_out(session, auth.organization.id)
    return await svc.send_report(
        session,
        auth.organization.id,
        email_sender=get_email_sender(),
        gateway=get_whatsapp_gateway(),
        send_email=settings_out.send_email,
        send_whatsapp=settings_out.send_whatsapp,
    )
