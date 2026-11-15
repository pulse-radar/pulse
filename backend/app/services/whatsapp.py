"""WhatsApp number verification and reminder delivery."""

import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta

import phonenumbers
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import PulseError
from app.domain.enums import NotificationChannel, NotificationStatus
from app.integrations.whatsapp.base import WhatsAppGateway
from app.models.notification import Notification, NotificationDelivery, NotificationPreference
from app.models.organization import Membership
from app.models.user import User, WhatsAppVerification

logger = logging.getLogger("pulse.whatsapp")

CODE_TTL_MINUTES = 10
CODE_MAX_ATTEMPTS = 5
DELIVERY_MAX_ATTEMPTS = 5
DELIVERY_MAX_AGE = timedelta(hours=24)
PROVIDER_NAME = "whatsapp"

# Individual WhatsApp messages (own reminders, creating own tasks): everyone except read-only
# viewers. Members are usually registered by an admin and confirm by answering "SIM".
INDIVIDUAL_ROLES = frozenset({"OWNER", "ADMIN", "MEMBER"})


async def has_individual_role(session: AsyncSession, user_id, organization_id) -> bool:
    role = await session.scalar(
        select(Membership.role).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
            Membership.is_active.is_(True),
        )
    )
    return role in INDIVIDUAL_ROLES


# Only time-sensitive notifications go to WhatsApp (keeps volume low → lower ban risk).
WHATSAPP_NOTIFICATION_TYPES = frozenset(
    {"REMINDER_UPCOMING", "REMINDER_TODAY", "REMINDER_OVERDUE", "TASK_ASSIGNED"}
)


def normalize_phone(raw: str, default_region: str = "BR") -> str:
    """Digits-only E.164 (e.g. 5511987654321). Numbers without +country default to Brazil."""
    try:
        parsed = phonenumbers.parse(raw.strip(), default_region)
    except phonenumbers.NumberParseException as exc:
        raise PulseError(code="INVALID_PHONE", message="Número de telefone inválido.", status_code=422) from exc
    if not phonenumbers.is_valid_number(parsed):
        raise PulseError(code="INVALID_PHONE", message="Número de telefone inválido.", status_code=422)
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164).lstrip("+")


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    return f"+{phone[:2]} •••• {phone[-4:]}" if len(phone) > 6 else phone


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _unavailable() -> PulseError:
    return PulseError(
        code="WHATSAPP_UNAVAILABLE",
        message="O envio por WhatsApp está indisponível no momento. Tente mais tarde.",
        status_code=503,
    )


class WhatsAppService:
    def __init__(
        self, session: AsyncSession, gateway: WhatsAppGateway | None, settings: Settings | None = None
    ) -> None:
        self.session = session
        self.gateway = gateway
        self.settings = settings or get_settings()

    @property
    def available(self) -> bool:
        return self.gateway is not None and self.gateway.status().can_send

    async def request_code(self, user: User, raw_phone: str, role: str | None = None) -> str:
        if role is not None and role not in INDIVIDUAL_ROLES:
            raise PulseError(
                code="WHATSAPP_ADMINS_ONLY",
                message="Seu acesso é somente leitura: os lembretes chegam pelo grupo da equipe.",
                status_code=403,
            )
        phone = normalize_phone(raw_phone)
        if not self.available:
            raise _unavailable()

        now = datetime.now(UTC)
        recent = await self.session.scalar(
            select(func.count(WhatsAppVerification.id)).where(
                WhatsAppVerification.user_id == user.id,
                WhatsAppVerification.created_at >= now - timedelta(hours=1),
            )
        )
        if int(recent or 0) >= self.settings.whatsapp_verification_max_per_hour:
            raise PulseError(
                code="WHATSAPP_RATE_LIMITED",
                message="Muitos códigos enviados. Aguarde um pouco e tente novamente.",
                status_code=429,
            )

        await self.session.execute(
            update(WhatsAppVerification)
            .where(WhatsAppVerification.user_id == user.id, WhatsAppVerification.used_at.is_(None))
            .values(used_at=now)
        )
        code = f"{secrets.randbelow(1_000_000):06d}"
        self.session.add(
            WhatsAppVerification(
                user_id=user.id,
                phone=phone,
                code_hash=_hash(code),
                expires_at=now + timedelta(minutes=CODE_TTL_MINUTES),
                attempts=0,
            )
        )
        await self.session.flush()

        assert self.gateway is not None
        result = await self.gateway.send_text(
            phone,
            f"*PULSE* — seu código de verificação é *{code}*.\n"
            f"Ele expira em {CODE_TTL_MINUTES} minutos. Se você não pediu, ignore esta mensagem.",
        )
        if not result.success:
            if not result.retryable:
                raise PulseError(code="PHONE_NOT_ON_WHATSAPP", message="Este número não tem WhatsApp.", status_code=422)
            raise _unavailable()
        return phone

    async def verify(self, user: User, organization_id, code: str) -> str:
        now = datetime.now(UTC)
        pending = await self.session.scalar(
            select(WhatsAppVerification)
            .where(WhatsAppVerification.user_id == user.id, WhatsAppVerification.used_at.is_(None))
            .order_by(WhatsAppVerification.created_at.desc())
            .limit(1)
        )
        invalid = PulseError(code="WHATSAPP_CODE_INVALID", message="Código inválido ou expirado.", status_code=400)
        if pending is None:
            raise invalid
        expires = pending.expires_at if pending.expires_at.tzinfo else pending.expires_at.replace(tzinfo=UTC)
        if expires < now or pending.attempts >= CODE_MAX_ATTEMPTS:
            raise invalid
        if not hmac.compare_digest(pending.code_hash, _hash(code.strip())):
            pending.attempts += 1
            await self.session.flush()
            # Persist the failed attempt even though the request ends in an error.
            await self.session.commit()
            raise invalid

        pending.used_at = now
        user.whatsapp_phone = pending.phone
        user.whatsapp_verified_at = now
        user.whatsapp_org_id = organization_id
        from app.services.notifications import NotificationService

        # Creates the preference row with defaults when the user never opened the page.
        pref_id = (await NotificationService(self.session, organization_id).get_preferences(user.id)).id
        pref = await self.session.get(NotificationPreference, pref_id)
        if pref is not None:
            pref.whatsapp_enabled = True
        await self.session.flush()
        return pending.phone

    async def remove(self, user: User) -> None:
        user.whatsapp_phone = None
        user.whatsapp_verified_at = None
        await self.session.execute(
            update(NotificationPreference)
            .where(NotificationPreference.user_id == user.id)
            .values(whatsapp_enabled=False)
        )
        await self.session.flush()


def format_whatsapp_message(notification: Notification, frontend_url: str) -> str:
    link = f"{frontend_url.rstrip('/')}/tasks" if notification.entity_type == "TASK" else frontend_url
    hint = "\n_Já fez? Responda *feito* nesta mensagem._" if notification.entity_type == "TASK" else ""
    return f"🔔 *PULSE* — {notification.title}\n{notification.message}{hint}\n\n{link}"


async def enqueue_whatsapp_delivery(
    session: AsyncSession,
    *,
    organization_id,
    user_id,
    notification_id,
    notification_type: str,
    idempotency_key: str,
    reminder_id=None,
) -> bool:
    """Queue a WhatsApp copy of a notification for a verified, opted-in user."""
    if notification_type not in WHATSAPP_NOTIFICATION_TYPES or notification_id is None:
        return False
    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active or not user.whatsapp_phone or user.whatsapp_verified_at is None:
        return False
    if not await has_individual_role(session, user_id, organization_id):
        return False
    key = f"del:{NotificationChannel.WHATSAPP.value}:{idempotency_key}"
    if await session.scalar(select(NotificationDelivery.id).where(NotificationDelivery.idempotency_key == key)):
        return False
    session.add(
        NotificationDelivery(
            organization_id=organization_id,
            notification_id=notification_id,
            reminder_id=reminder_id,
            channel=NotificationChannel.WHATSAPP.value,
            provider=PROVIDER_NAME,
            recipient=user.whatsapp_phone,
            status=NotificationStatus.PENDING.value,
            attempts=0,
            idempotency_key=key,
        )
    )
    await session.flush()
    return True


async def process_whatsapp_deliveries(
    session: AsyncSession,
    gateway: WhatsAppGateway | None,
    *,
    limit: int = 5,
    now: datetime | None = None,
    frontend_url: str | None = None,
) -> dict[str, int]:
    """Send queued WhatsApp deliveries. Safe to overlap (FOR UPDATE SKIP LOCKED)."""
    now = now or datetime.now(UTC)
    stats = {"sent": 0, "failed": 0, "waiting": 0}
    base = select(NotificationDelivery).where(
        NotificationDelivery.channel == NotificationChannel.WHATSAPP.value,
        NotificationDelivery.status == NotificationStatus.PENDING.value,
    )

    if gateway is None or not gateway.status().can_send:
        # Not connected: keep the queue, but give up on stale items.
        stale = list(
            (await session.execute(base.where(NotificationDelivery.created_at < now - DELIVERY_MAX_AGE))).scalars()
        )
        for d in stale:
            d.status = NotificationStatus.FAILED.value
            d.last_error = "WhatsApp desconectado por mais de 24h."
            stats["failed"] += 1
        await session.flush()
        return stats

    stmt = base.order_by(NotificationDelivery.created_at.asc()).limit(limit)
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    deliveries = list((await session.execute(stmt)).scalars())
    url = frontend_url or get_settings().frontend_url

    for d in deliveries:
        notif = await session.get(Notification, d.notification_id) if d.notification_id else None
        if notif is None:
            d.status = NotificationStatus.CANCELLED.value
            continue
        result = await gateway.send_text(d.recipient, format_whatsapp_message(notif, url))
        d.attempts += 1
        if result.success:
            d.status = NotificationStatus.SENT.value
            d.sent_at = now
            d.external_id = (result.external_message_id or "")[:128] or None
            d.last_error = None
            stats["sent"] += 1
        else:
            d.last_error = (result.error or "erro")[:500]
            if not result.retryable or d.attempts >= DELIVERY_MAX_ATTEMPTS:
                d.status = NotificationStatus.FAILED.value
                stats["failed"] += 1
            else:
                stats["waiting"] += 1
    await session.flush()
    return stats
