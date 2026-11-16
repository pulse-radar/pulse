"""Two-step verification: a 6-digit code by WhatsApp (confirmed number) or e-mail.

- Login: password OK + mfa_enabled -> a LOGIN challenge is sent; tokens only after the code.
- Setup: enabling requires typing a code sent now (proves the channel works).
- Codes: 10 minutes, 5 attempts, single use, only the hash is stored. If WhatsApp fails the
  code goes by e-mail, so nobody gets locked out by a disconnected WhatsApp.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PulseError, UnauthorizedError
from app.models.organization import Membership
from app.models.user import MfaChallenge, User
from app.repositories.audit import ActivityLogRepository

logger = logging.getLogger("pulse.mfa")

CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
RESEND_AFTER = timedelta(seconds=30)
Channel = Literal["WHATSAPP", "EMAIL"]


class MfaChallengeOut(BaseModel):
    mfa_required: bool = True
    challenge_id: UUID
    channel: Channel
    destination: str


class MfaVerifyRequest(BaseModel):
    challenge_id: UUID
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class MfaChallengeRef(BaseModel):
    challenge_id: UUID


class MfaSetupRequest(BaseModel):
    channel: Channel


class MfaDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class MfaStatus(BaseModel):
    enabled: bool
    channel: Channel | None
    whatsapp_available: bool
    email_available: bool


def _hash(challenge_id: UUID, code: str) -> str:
    return hashlib.sha256(f"{challenge_id}:{code}".encode()).hexdigest()


def _mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:2]}•••@{domain}"


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def _whatsapp_ready(user: User) -> bool:
    from app.integrations.whatsapp.registry import get_whatsapp_gateway

    gw = get_whatsapp_gateway()
    return bool(user.whatsapp_phone and user.whatsapp_verified_at and gw is not None and gw.status().can_send)


def _email_ready() -> bool:
    from app.integrations.email import get_email_sender

    return get_email_sender() is not None


async def status_for(user: User) -> MfaStatus:
    return MfaStatus(
        enabled=user.mfa_enabled,
        channel=user.mfa_channel,  # type: ignore[arg-type]
        whatsapp_available=bool(user.whatsapp_phone and user.whatsapp_verified_at),
        email_available=_email_ready(),
    )


async def _deliver(user: User, channel: str, code: str) -> str | None:
    """Sends the code; returns the channel actually used (falls back to e-mail) or None."""
    text = f"🔐 Seu código de acesso ao PULSE: *{code}*\nVale por 10 minutos. Não compartilhe com ninguém."
    if channel == "WHATSAPP" and await _whatsapp_ready(user):
        from app.integrations.whatsapp.registry import get_whatsapp_gateway

        try:
            if (await get_whatsapp_gateway().send_text(user.whatsapp_phone, text)).success:  # type: ignore[union-attr]
                return "WHATSAPP"
        except Exception:  # noqa: BLE001
            logger.warning("MFA code via WhatsApp failed; trying e-mail")
    from app.integrations.email import OutgoingEmail, get_email_sender

    sender = get_email_sender()
    if sender is None:
        return None
    try:
        await sender.send(
            OutgoingEmail(
                to=user.email,
                subject=f"PULSE: seu código de acesso é {code}",
                html=f"<p>Seu código de acesso ao PULSE:</p><p style='font-size:28px;font-weight:700;letter-spacing:6px'>{code}</p>"
                "<p>Vale por 10 minutos. Se não foi você tentando entrar, troque sua senha.</p>",
                text=text.replace("*", ""),
            )
        )
        return "EMAIL"
    except Exception:  # noqa: BLE001
        logger.warning("MFA code via e-mail failed")
        return None


async def _audit(session: AsyncSession, user: User, action: str, meta: dict | None = None) -> None:
    org_id = await session.scalar(
        select(Membership.organization_id).where(Membership.user_id == user.id, Membership.is_active.is_(True)).limit(1)
    )
    if org_id is not None:
        await ActivityLogRepository(session, org_id).record(
            actor_id=user.id, entity_type="USER", entity_id=user.id, action=action, metadata_json=meta
        )


async def start_challenge(
    session: AsyncSession, user: User, *, purpose: str, channel: str, remember_me: bool = False
) -> MfaChallengeOut:
    # Only one open code per person and purpose.
    await session.execute(
        update(MfaChallenge)
        .where(MfaChallenge.user_id == user.id, MfaChallenge.purpose == purpose, MfaChallenge.used_at.is_(None))
        .values(used_at=datetime.now(UTC))
    )
    challenge = MfaChallenge(
        user_id=user.id, purpose=purpose, channel=channel, code_hash="-", remember_me=remember_me,
        expires_at=datetime.now(UTC) + CODE_TTL,
    )
    session.add(challenge)
    await session.flush()
    code = f"{secrets.randbelow(10**6):06d}"
    challenge.code_hash = _hash(challenge.id, code)
    used = await _deliver(user, channel, code)
    if used is None:
        raise PulseError(code="MFA_DELIVERY_FAILED", message="Não foi possível enviar o código agora. Tente de novo em instantes.", status_code=503)
    challenge.channel = used
    await session.flush()
    destination = _mask_email(user.email) if used == "EMAIL" else f"WhatsApp final {user.whatsapp_phone[-4:]}"  # type: ignore[index]
    return MfaChallengeOut(challenge_id=challenge.id, channel=used, destination=destination)  # type: ignore[arg-type]


async def resend(session: AsyncSession, challenge_id: UUID) -> MfaChallengeOut:
    ch = await session.get(MfaChallenge, challenge_id)
    if ch is None or ch.used_at is not None or _utc(ch.expires_at) < datetime.now(UTC):
        raise UnauthorizedError(code="MFA_EXPIRED", message="O código expirou. Entre de novo.")
    if datetime.now(UTC) - _utc(ch.created_at) < RESEND_AFTER:
        raise PulseError(code="MFA_WAIT", message="Aguarde alguns segundos para pedir outro código.", status_code=429)
    user = await session.get(User, ch.user_id)
    return await start_challenge(session, user, purpose=ch.purpose, channel=user.mfa_channel or ch.channel, remember_me=ch.remember_me)  # type: ignore[arg-type]


async def verify(session: AsyncSession, challenge_id: UUID, code: str, *, purpose: str, user_id: UUID | None = None) -> tuple[User, MfaChallenge]:
    ch = await session.get(MfaChallenge, challenge_id)
    if ch is None or ch.purpose != purpose or (user_id is not None and ch.user_id != user_id):
        raise UnauthorizedError(code="MFA_INVALID", message="Código inválido.")
    if ch.used_at is not None or _utc(ch.expires_at) < datetime.now(UTC) or ch.attempts >= MAX_ATTEMPTS:
        raise UnauthorizedError(code="MFA_EXPIRED", message="O código expirou ou foi usado. Peça um novo.")
    user = await session.get(User, ch.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError(code="MFA_INVALID", message="Código inválido.")
    if not hmac.compare_digest(ch.code_hash, _hash(ch.id, code)):
        ch.attempts += 1
        if ch.attempts >= MAX_ATTEMPTS:
            ch.used_at = datetime.now(UTC)
        await _audit(session, user, "MFA_CHALLENGE_FAILED", {"attempts": ch.attempts})
        await session.commit()  # keep the attempt even though this request fails
        left = MAX_ATTEMPTS - ch.attempts
        raise UnauthorizedError(
            code="MFA_WRONG_CODE",
            message=f"Código incorreto. {left} tentativa(s) restante(s)." if left else "Muitas tentativas. Entre de novo.",
        )
    ch.used_at = datetime.now(UTC)
    await session.flush()
    return user, ch


async def enable(session: AsyncSession, user: User, challenge_id: UUID, code: str) -> MfaStatus:
    _, ch = await verify(session, challenge_id, code, purpose="SETUP", user_id=user.id)
    user.mfa_enabled = True
    user.mfa_channel = ch.channel
    await _audit(session, user, "MFA_ENABLED", {"channel": ch.channel})
    await session.flush()
    return await status_for(user)


async def disable(session: AsyncSession, user: User, password: str) -> MfaStatus:
    from app.core.security import verify_password

    if not verify_password(password, user.password_hash):
        raise UnauthorizedError(code="INVALID_PASSWORD", message="Senha incorreta.")
    user.mfa_enabled = False
    await _audit(session, user, "MFA_DISABLED")
    await session.flush()
    return await status_for(user)
