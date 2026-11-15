"""WhatsApp: each user's number confirmation + platform admin pairing of the sender."""

from datetime import datetime

import segno
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, PulseError
from app.integrations.whatsapp.registry import get_whatsapp_gateway
from app.services.whatsapp import WhatsAppService, mask_phone, normalize_phone

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


class WhatsAppMe(BaseModel):
    enabled: bool  # provider configured on this server
    available: bool  # sender number connected right now
    phone: str | None = None  # masked
    verified: bool = False
    is_platform_admin: bool = False


class PhoneRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=25)


class CodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class CodeSent(BaseModel):
    phone: str
    expires_in_minutes: int = 10


class GatewayStatusOut(BaseModel):
    provider: str
    state: str
    qr_svg: str | None = None
    qr_generated_at: datetime | None = None
    phone: str | None = None
    last_error: str | None = None


class TestMessage(BaseModel):
    phone: str = Field(min_length=8, max_length=25)


def _me(auth: AuthContext) -> WhatsAppMe:
    gateway = get_whatsapp_gateway()
    return WhatsAppMe(
        enabled=gateway is not None,
        available=gateway is not None and gateway.status().can_send,
        phone=mask_phone(auth.user.whatsapp_phone),
        verified=auth.user.whatsapp_verified_at is not None and bool(auth.user.whatsapp_phone),
        is_platform_admin=get_settings().is_platform_admin(auth.user.email),
    )


@router.get("/me", response_model=WhatsAppMe)
async def whatsapp_me(auth: AuthContext = Depends(get_current_auth)) -> WhatsAppMe:
    return _me(auth)


@router.post("/me/phone", response_model=CodeSent)
async def request_verification_code(
    payload: PhoneRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> CodeSent:
    phone = await WhatsAppService(session, get_whatsapp_gateway()).request_code(auth.user, payload.phone)
    return CodeSent(phone=mask_phone(phone) or "")


@router.post("/me/verify", response_model=WhatsAppMe)
async def verify_code(
    payload: CodeRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> WhatsAppMe:
    await WhatsAppService(session, get_whatsapp_gateway()).verify(auth.user, auth.organization.id, payload.code)
    return _me(auth)


@router.delete("/me/phone", response_model=WhatsAppMe)
async def remove_phone(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> WhatsAppMe:
    await WhatsAppService(session, get_whatsapp_gateway()).remove(auth.user)
    return _me(auth)


# ---------------------------------------------------------------- platform admin
def require_platform_admin(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
    if not get_settings().is_platform_admin(auth.user.email):
        raise ForbiddenError(code="PLATFORM_ADMIN_ONLY", message="Apenas o administrador da plataforma.")
    return auth


def _gateway_or_error():
    gateway = get_whatsapp_gateway()
    if gateway is None:
        raise PulseError(
            code="WHATSAPP_DISABLED",
            message="WhatsApp não está habilitado neste servidor (WHATSAPP_PROVIDER).",
            status_code=409,
        )
    return gateway


def _status_out(gateway) -> GatewayStatusOut:
    st = gateway.status()
    qr_svg = None
    if st.qr:
        qr_svg = segno.make(st.qr, error="l").svg_data_uri(scale=6, border=2, dark="#0f172a", light="#ffffff")
    return GatewayStatusOut(
        provider=st.provider,
        state=st.state,
        qr_svg=qr_svg,
        qr_generated_at=st.qr_generated_at,
        phone=mask_phone(st.phone),
        last_error=st.last_error,
    )


@router.get("/admin/status", response_model=GatewayStatusOut)
async def gateway_status(_auth: AuthContext = Depends(require_platform_admin)) -> GatewayStatusOut:
    return _status_out(_gateway_or_error())


@router.post("/admin/connect", response_model=GatewayStatusOut)
async def gateway_connect(_auth: AuthContext = Depends(require_platform_admin)) -> GatewayStatusOut:
    gateway = _gateway_or_error()
    await gateway.pair()
    return _status_out(gateway)


@router.post("/admin/logout", response_model=GatewayStatusOut)
async def gateway_logout(_auth: AuthContext = Depends(require_platform_admin)) -> GatewayStatusOut:
    gateway = _gateway_or_error()
    await gateway.logout()
    return _status_out(gateway)


@router.post("/admin/test")
async def gateway_test(
    payload: TestMessage, _auth: AuthContext = Depends(require_platform_admin)
) -> dict:
    gateway = _gateway_or_error()
    result = await gateway.send_text(
        normalize_phone(payload.phone), "✅ *PULSE* — teste de envio pelo WhatsApp funcionando."
    )
    if not result.success:
        raise PulseError(code="WHATSAPP_SEND_FAILED", message=result.error or "Falha no envio.", status_code=502)
    return {"status": "sent"}
