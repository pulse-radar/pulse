"""WhatsApp: each user's number confirmation + platform admin pairing of the sender."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

import segno
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, PulseError
from app.domain.enums import MembershipRole
from app.integrations.whatsapp.registry import get_whatsapp_gateway
from app.services.whatsapp import INDIVIDUAL_ROLES, WhatsAppService, mask_phone, normalize_phone
from app.services.whatsapp_groups import WhatsAppGroupService, _target_name

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


class WhatsAppMe(BaseModel):
    enabled: bool  # provider configured on this server
    available: bool  # sender number connected right now
    phone: str | None = None  # masked
    verified: bool = False
    is_platform_admin: bool = False
    individual_allowed: bool = False  # OWNER/ADMIN of the current workspace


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
        individual_allowed=auth.role in INDIVIDUAL_ROLES,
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
    phone = await WhatsAppService(session, get_whatsapp_gateway()).request_code(
        auth.user, payload.phone, role=auth.role
    )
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


# ------------------------------------------------------- groups (workspace admins)
class GroupLinkCreate(BaseModel):
    target_type: Literal["TEAM", "PROJECT", "ORGANIZATION"]
    target_id: UUID | None = None  # ignored for ORGANIZATION (whole workspace)
    invite_link: str = Field(min_length=10, max_length=300)
    digest_hour: int = Field(default=9, ge=0, le=23)
    digest_minute: int = Field(default=0, ge=0, le=59)
    weekdays_only: bool = True


class GroupLinkUpdate(BaseModel):
    enabled: bool | None = None
    digest_hour: int | None = Field(default=None, ge=0, le=23)
    digest_minute: int | None = Field(default=None, ge=0, le=59)
    weekdays_only: bool | None = None


class GroupLinkOut(BaseModel):
    id: UUID
    target_type: str
    target_id: UUID
    target_name: str | None
    group_name: str
    enabled: bool
    digest_hour: int
    digest_minute: int
    weekdays_only: bool
    timezone: str
    last_digest_on: date | None
    last_error: str | None


def _link_out(link, target_name: str | None) -> GroupLinkOut:
    return GroupLinkOut(
        id=link.id,
        target_type=link.target_type,
        target_id=link.target_id,
        target_name=target_name,
        group_name=link.group_name,
        enabled=link.enabled,
        digest_hour=link.digest_hour,
        digest_minute=link.digest_minute,
        weekdays_only=link.weekdays_only,
        timezone=link.timezone,
        last_digest_on=link.last_digest_on,
        last_error=link.last_error,
    )


workspace_admin = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


def _groups(session: AsyncSession, auth: AuthContext) -> WhatsAppGroupService:
    return WhatsAppGroupService(session, auth.organization.id, get_whatsapp_gateway())


@router.get("/groups", response_model=list[GroupLinkOut])
async def list_groups(
    auth: AuthContext = Depends(workspace_admin), session: AsyncSession = Depends(get_db_session)
) -> list[GroupLinkOut]:
    return [_link_out(lk, name) for lk, name in await _groups(session, auth).list()]


@router.post("/groups", response_model=GroupLinkOut, status_code=201)
async def link_group(
    payload: GroupLinkCreate,
    auth: AuthContext = Depends(workspace_admin),
    session: AsyncSession = Depends(get_db_session),
) -> GroupLinkOut:
    svc = _groups(session, auth)
    link = await svc.create(**payload.model_dump(), actor_id=auth.user.id)
    return _link_out(link, await _target_name(session, auth.organization.id, link.target_type, link.target_id))


@router.patch("/groups/{link_id}", response_model=GroupLinkOut)
async def update_group(
    link_id: UUID,
    payload: GroupLinkUpdate,
    auth: AuthContext = Depends(workspace_admin),
    session: AsyncSession = Depends(get_db_session),
) -> GroupLinkOut:
    link = await _groups(session, auth).update(link_id, payload.model_dump(exclude_unset=True))
    return _link_out(link, await _target_name(session, auth.organization.id, link.target_type, link.target_id))


@router.delete("/groups/{link_id}", status_code=204)
async def unlink_group(
    link_id: UUID,
    leave: bool = True,
    auth: AuthContext = Depends(workspace_admin),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await _groups(session, auth).delete(link_id, leave_group=leave)
    return Response(status_code=204)


@router.post("/groups/{link_id}/send-now")
async def send_group_digest_now(
    link_id: UUID,
    auth: AuthContext = Depends(workspace_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    await _groups(session, auth).send_now(link_id, get_settings().frontend_url)
    return {"status": "sent"}
