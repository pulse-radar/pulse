"""Phone/computer notifications (Web Push) — works without WhatsApp.

The same notifications shown in the bell (reminders, assignments, approvals) are queued as
PUSH deliveries and sent by the tick, like WhatsApp. VAPID keys are generated on first use and
kept in `system_settings` (or come from VAPID_PRIVATE_KEY / VAPID_PUBLIC_KEY when set).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.enums import NotificationChannel, NotificationStatus
from app.models.notification import Notification, NotificationDelivery
from app.models.push import PushSubscription, SystemSetting

logger = logging.getLogger("pulse.push")

PROVIDER = "webpush"
MAX_FAILURES = 5
DELIVERY_MAX_AGE = timedelta(hours=24)
KEY_PRIVATE = "vapid_private_pem"
KEY_PUBLIC = "vapid_public_key"


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)
    p256dh: str = Field(min_length=10, max_length=200)
    auth: str = Field(min_length=4, max_length=100)


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


async def vapid_keys(session: AsyncSession) -> tuple[str, str]:
    """(private PEM, public key for the browser). Generated once, then reused."""
    import os

    env_priv, env_pub = os.environ.get("VAPID_PRIVATE_KEY"), os.environ.get("VAPID_PUBLIC_KEY")
    if env_priv and env_pub:
        return env_priv.replace("\\n", "\n"), env_pub
    rows = {r.key: r.value for r in await session.scalars(select(SystemSetting).where(SystemSetting.key.in_([KEY_PRIVATE, KEY_PUBLIC])))}
    if KEY_PRIVATE in rows and KEY_PUBLIC in rows:
        return rows[KEY_PRIVATE], rows[KEY_PUBLIC]

    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid

    v = Vapid()
    v.generate_keys()
    private_pem = v.private_pem().decode()
    public = _b64url(v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    session.add_all([SystemSetting(key=KEY_PRIVATE, value=private_pem), SystemSetting(key=KEY_PUBLIC, value=public)])
    await session.flush()
    return private_pem, public


async def subscribe(session: AsyncSession, user_id: UUID, sub: PushSubscriptionIn, user_agent: str | None) -> None:
    row = await session.scalar(select(PushSubscription).where(PushSubscription.endpoint == sub.endpoint))
    if row is None:
        session.add(
            PushSubscription(user_id=user_id, endpoint=sub.endpoint, p256dh=sub.p256dh, auth=sub.auth, user_agent=(user_agent or "")[:300] or None)
        )
    else:  # same device, maybe another person logged in now
        row.user_id, row.p256dh, row.auth, row.failures = user_id, sub.p256dh, sub.auth, 0
    await session.flush()


async def unsubscribe(session: AsyncSession, user_id: UUID, endpoint: str) -> None:
    await session.execute(delete(PushSubscription).where(PushSubscription.endpoint == endpoint, PushSubscription.user_id == user_id))


async def device_count(session: AsyncSession, user_id: UUID) -> int:
    return len((await session.scalars(select(PushSubscription.id).where(PushSubscription.user_id == user_id))).all())


async def enqueue_push_delivery(
    session: AsyncSession, *, organization_id: UUID, user_id: UUID, notification_id: UUID, idempotency_key: str, reminder_id=None
) -> bool:
    if await session.scalar(select(PushSubscription.id).where(PushSubscription.user_id == user_id).limit(1)) is None:
        return False
    key = f"del:{NotificationChannel.PUSH.value}:{idempotency_key}"
    if await session.scalar(select(NotificationDelivery.id).where(NotificationDelivery.idempotency_key == key)):
        return False
    session.add(
        NotificationDelivery(
            organization_id=organization_id,
            notification_id=notification_id,
            reminder_id=reminder_id,
            channel=NotificationChannel.PUSH.value,
            provider=PROVIDER,
            recipient=str(user_id),
            status=NotificationStatus.PENDING.value,
            attempts=0,
            idempotency_key=key,
        )
    )
    await session.flush()
    return True


def payload_for(notif: Notification) -> dict:
    url = f"/tasks?task={notif.entity_id}" if notif.entity_type == "TASK" and notif.entity_id else "/notifications"
    return {"title": notif.title, "body": notif.message[:300], "url": url, "tag": f"{notif.entity_type or 'n'}:{notif.entity_id or notif.id}"}


def _send_one(sub: PushSubscription, data: dict, private_pem: str, subject: str) -> int:
    """Blocking HTTP call (runs in a thread). Returns the push service status code."""
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    try:
        resp = webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(data, ensure_ascii=False),
            vapid_private_key=Vapid.from_pem(private_pem.encode()),
            vapid_claims={"sub": subject},
            ttl=12 * 3600,
            timeout=10,
        )
        return getattr(resp, "status_code", 201)
    except WebPushException as exc:
        return getattr(exc.response, "status_code", 0) or 0
    except Exception as exc:  # noqa: BLE001 — network errors count as a failed attempt
        logger.warning("Push send failed: %s", type(exc).__name__)
        return 0


# Replaced in tests.
SENDER = _send_one


async def send_to_user(session: AsyncSession, user_id: UUID, data: dict) -> int:
    """Sends to every device of the person; drops devices that unsubscribed. Returns devices reached."""
    subs = list((await session.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id))).all())
    if not subs:
        return 0
    private_pem, _ = await vapid_keys(session)
    from email.utils import parseaddr

    # Push services want a contact for the sender (VAPID "sub"); use the PULSE e-mail sender.
    address = parseaddr(get_settings().email_from)[1]
    subject = f"mailto:{address}" if "@" in address else "mailto:no-reply@pulse.app"
    reached = 0
    for sub in subs:
        status = await asyncio.to_thread(SENDER, sub, data, private_pem, subject)
        if 200 <= status < 300:
            sub.failures = 0
            sub.last_success_at = datetime.now(UTC)
            reached += 1
        elif status in (404, 410):  # the browser removed the permission / device gone
            await session.delete(sub)
        else:
            sub.failures += 1
            if sub.failures >= MAX_FAILURES:
                await session.delete(sub)
    await session.flush()
    return reached


async def process_push_deliveries(session: AsyncSession, *, limit: int = 20, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    stats = {"sent": 0, "failed": 0}
    stmt = (
        select(NotificationDelivery)
        .where(
            NotificationDelivery.channel == NotificationChannel.PUSH.value,
            NotificationDelivery.status == NotificationStatus.PENDING.value,
        )
        .order_by(NotificationDelivery.created_at.asc())
        .limit(limit)
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    for d in list((await session.execute(stmt)).scalars()):
        notif = await session.get(Notification, d.notification_id) if d.notification_id else None
        created = d.created_at if d.created_at.tzinfo else d.created_at.replace(tzinfo=UTC)
        if notif is None or now - created > DELIVERY_MAX_AGE:
            d.status = NotificationStatus.CANCELLED.value
            continue
        d.attempts += 1
        try:
            reached = await send_to_user(session, UUID(d.recipient), payload_for(notif))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Push delivery failed: %s", exc)
            reached = 0
        if reached:
            d.status = NotificationStatus.SENT.value
            d.sent_at = now
            stats["sent"] += 1
        else:
            d.status = NotificationStatus.FAILED.value
            d.last_error = "Nenhum aparelho recebeu."
            stats["failed"] += 1
    await session.flush()
    return stats
