"""Password reset: single-use, hashed, short-lived tokens; no account enumeration."""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import PulseError
from app.core.security import hash_password
from app.integrations.email import EmailDeliveryError, OutgoingEmail, get_email_sender
from app.models.user import PasswordResetToken, User
from app.repositories.user import UserRepository

logger = logging.getLogger("pulse.auth.reset")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@dataclass(frozen=True)
class PendingResetEmail:
    to: str
    name: str
    link: str
    minutes: int


def build_reset_email(pending: PendingResetEmail) -> OutgoingEmail:
    first = escape(pending.name.split(" ")[0]) if pending.name else ""
    link = escape(pending.link, quote=True)
    subject = "Redefinição de senha do PULSE"
    text = (
        f"Olá{', ' + first if first else ''}!\n\n"
        "Recebemos um pedido para redefinir a senha da sua conta no PULSE.\n"
        f"Para criar uma nova senha, acesse o link abaixo (válido por {pending.minutes} minutos):\n\n"
        f"{pending.link}\n\n"
        "Se você não fez esse pedido, ignore este e-mail: sua senha continua a mesma.\n\n"
        "— PULSE · Radar operacional"
    )
    html = f"""<!doctype html>
<html lang="pt-BR"><body style="margin:0;background:#06080f;font-family:Inter,Segoe UI,Arial,sans-serif;color:#e2e8f0">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#0d1220;border:1px solid #1e2a44;border-radius:18px;padding:36px">
<tr><td>
<p style="margin:0 0 4px;font-size:13px;letter-spacing:.3em;font-weight:700;color:#22d3ee">PULSE</p>
<h1 style="margin:16px 0 8px;font-size:22px;color:#ffffff">Redefinir sua senha</h1>
<p style="margin:0 0 20px;font-size:15px;line-height:1.6;color:#94a3b8">Olá{', ' + first if first else ''}! Recebemos um pedido para redefinir a senha da sua conta.
O link abaixo vale por <strong style="color:#e2e8f0">{pending.minutes} minutos</strong> e pode ser usado uma única vez.</p>
<p style="margin:0 0 24px"><a href="{link}" style="display:inline-block;background:linear-gradient(90deg,#6366f1,#7c3aed,#06b6d4);background-color:#6366f1;color:#ffffff;text-decoration:none;font-weight:600;padding:13px 26px;border-radius:12px">Criar nova senha</a></p>
<p style="margin:0 0 6px;font-size:12px;color:#64748b">Se o botão não funcionar, copie este endereço:</p>
<p style="margin:0 0 24px;font-size:12px;word-break:break-all;color:#a5b4fc">{link}</p>
<p style="margin:0;font-size:13px;line-height:1.6;color:#64748b">Não foi você? Ignore este e-mail — sua senha continua a mesma.</p>
</td></tr></table>
</td></tr></table></body></html>"""
    return OutgoingEmail(to=pending.to, subject=subject, html=html, text=text)


class PasswordResetService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.users = UserRepository(session)

    async def request_reset(self, email: str) -> PendingResetEmail | None:
        """Creates a token when the account exists and is under the rate limit.

        Always returns quickly and never reveals whether the e-mail is registered:
        callers must respond identically whatever this returns.
        """
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            return None
        since = _now() - timedelta(hours=1)
        recent = (
            await self.session.execute(
                select(func.count(PasswordResetToken.id)).where(
                    PasswordResetToken.user_id == user.id, PasswordResetToken.created_at >= since
                )
            )
        ).scalar_one()
        if recent >= self.settings.password_reset_max_per_hour:
            logger.info("Password reset rate limit reached for a user")
            return None

        # Only the newest link stays valid.
        await self.session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=_now())
        )
        token = secrets.token_urlsafe(32)
        minutes = self.settings.password_reset_token_minutes
        self.session.add(
            PasswordResetToken(
                user_id=user.id, token_hash=hash_token(token), expires_at=_now() + timedelta(minutes=minutes)
            )
        )
        await self.session.flush()
        link = f"{self.settings.frontend_url.rstrip('/')}/reset-password?token={token}"
        return PendingResetEmail(to=user.email, name=user.full_name, link=link, minutes=minutes)

    async def _valid_token(self, token: str) -> PasswordResetToken | None:
        if not token or len(token) > 200:
            return None
        row = (
            await self.session.execute(
                select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token))
            )
        ).scalar_one_or_none()
        if row is None or row.used_at is not None or _aware(row.expires_at) <= _now():
            return None
        return row

    async def is_valid(self, token: str) -> bool:
        return (await self._valid_token(token)) is not None

    async def reset(self, token: str, new_password: str) -> User:
        row = await self._valid_token(token)
        if row is None:
            raise PulseError(
                code="RESET_TOKEN_INVALID",
                message="Este link de redefinição é inválido ou expirou. Solicite um novo.",
                status_code=400,
            )
        user = await self.users.get_by_id(row.user_id)
        if user is None or not user.is_active:
            raise PulseError(code="RESET_TOKEN_INVALID", message="Este link de redefinição é inválido ou expirou.", status_code=400)
        now = _now()
        user.password_hash = hash_password(new_password)
        # Every token issued before now (any device) stops working.
        user.password_changed_at = now
        await self.session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        await self.session.flush()
        return user


async def deliver_reset_email(pending: PendingResetEmail) -> None:
    """Background task: send the e-mail (or log the link in development)."""
    settings = get_settings()
    sender = get_email_sender(settings)
    if sender is None:
        if settings.app_env in ("development", "test"):
            logger.warning("E-mail não configurado — link de redefinição (apenas dev): %s", pending.link)
        else:
            logger.error("Password reset requested but no e-mail provider is configured")
        return
    try:
        await sender.send(build_reset_email(pending))
        logger.info("Password reset e-mail sent via %s", sender.name)
    except EmailDeliveryError as exc:
        logger.error("Password reset e-mail failed via %s: %s", sender.name, exc)
