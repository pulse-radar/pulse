"""Public webhooks for automatic capture (no PULSE session: each call proves itself).

- Google Drive / Agenda push channels: X-Goog-Channel-ID + X-Goog-Channel-Token (hash stored).
- Gmail via Pub/Sub push subscription: ?token=GOOGLE_PUBSUB_VERIFICATION_TOKEN.
- Meetings (Zoom, Teams, Fireflies, tl;dv, Zapier/Make...): secret per-person URL.

Handlers answer fast and do the actual sync after the response (BackgroundTasks).
"""

import base64
import json
import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import sha256_hex
from app.core.database import get_db_session
from app.core.exceptions import NotFoundError, PulseError, UnauthorizedError
from app.models.capture import CaptureChannel, CaptureConnection, CaptureEvent

logger = logging.getLogger("pulse.capture.webhooks")

router = APIRouter(prefix="/webhooks", tags=["webhooks"], include_in_schema=False)

MEETING_MAX_PER_HOUR = 60
MEETING_MAX_BYTES = 512 * 1024


async def _google_channel(
    kind: str,
    background: BackgroundTasks,
    session: AsyncSession,
    channel_id: str | None,
    token: str | None,
    state: str | None,
) -> Response:
    if not channel_id or not token:
        raise UnauthorizedError("INVALID_CHANNEL", "Missing channel credentials.")
    ch = await session.scalar(select(CaptureChannel).where(CaptureChannel.channel_id == channel_id[:64]))
    if ch is None or ch.kind != kind.upper():
        raise NotFoundError()  # Google stops notifying unknown channels
    if not secrets.compare_digest(ch.token_hash, sha256_hex(token)):
        raise UnauthorizedError("INVALID_CHANNEL", "Invalid channel token.")
    if state != "sync":  # "sync" is only the handshake sent when the channel is created
        from app.services.capture.sync import sync_by_id

        background.add_task(sync_by_id, ch.connection_id, {kind})
    return Response(status_code=200)


@router.post("/google/drive")
async def google_drive_push(
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    x_goog_channel_id: str | None = Header(default=None),
    x_goog_channel_token: str | None = Header(default=None),
    x_goog_resource_state: str | None = Header(default=None),
) -> Response:
    return await _google_channel("drive", background, session, x_goog_channel_id, x_goog_channel_token, x_goog_resource_state)


@router.post("/google/calendar")
async def google_calendar_push(
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    x_goog_channel_id: str | None = Header(default=None),
    x_goog_channel_token: str | None = Header(default=None),
    x_goog_resource_state: str | None = Header(default=None),
) -> Response:
    return await _google_channel(
        "calendar", background, session, x_goog_channel_id, x_goog_channel_token, x_goog_resource_state
    )


@router.post("/google/cronograma")
async def google_cronograma_push(
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
    x_goog_channel_id: str | None = Header(default=None),
    x_goog_channel_token: str | None = Header(default=None),
    x_goog_resource_state: str | None = Header(default=None),
) -> Response:
    return await _google_channel(
        "cronograma", background, session, x_goog_channel_id, x_goog_channel_token, x_goog_resource_state
    )


@router.post("/google/gmail")
async def google_gmail_push(
    request: Request,
    background: BackgroundTasks,
    token: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    expected = get_settings().google_pubsub_verification_token
    if not expected:
        raise NotFoundError()
    if not token or not secrets.compare_digest(token, expected):
        raise UnauthorizedError("INVALID_PUBSUB_TOKEN", "Invalid token.")
    try:
        envelope = await request.json()
        data = json.loads(base64.b64decode(envelope["message"]["data"]))
        email = str(data["emailAddress"]).lower()
    except (ValueError, KeyError, TypeError):
        return Response(status_code=204)  # malformed: acknowledge so Pub/Sub does not retry forever
    ids = (
        await session.execute(
            select(CaptureConnection.id).where(
                func.lower(CaptureConnection.google_email) == email,
                CaptureConnection.gmail_enabled.is_(True),
                CaptureConnection.google_status == "ACTIVE",
            )
        )
    ).scalars().all()
    from app.services.capture.sync import sync_by_id

    for conn_id in ids:
        background.add_task(sync_by_id, conn_id, {"gmail"})
    return Response(status_code=204)


@router.post("/meetings/{token}", status_code=202)
async def meeting_webhook(
    token: str,
    request: Request,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    from app.services.capture import ingest
    from app.services.capture.text import meeting_payload_to_text

    conn = await session.scalar(select(CaptureConnection).where(CaptureConnection.meeting_token_hash == sha256_hex(token)))
    if conn is None:
        raise NotFoundError()
    raw = await request.body()
    if len(raw) > MEETING_MAX_BYTES:
        raise PulseError("PAYLOAD_TOO_LARGE", "Conteúdo grande demais (máx. 512 KB).", 413)
    recent = await session.scalar(
        select(func.count(CaptureEvent.id)).where(
            CaptureEvent.connection_id == conn.id,
            CaptureEvent.source == "MEETING",
            CaptureEvent.created_at >= datetime.now(UTC) - timedelta(hours=1),
        )
    )
    if int(recent or 0) >= MEETING_MAX_PER_HOUR:
        raise PulseError("RATE_LIMITED", "Muitas reuniões nesta hora. Tente mais tarde.", 429)
    try:
        payload = json.loads(raw or b"{}")
        if not isinstance(payload, dict):
            raise ValueError
    except ValueError:
        text = raw.decode("utf-8", errors="replace")
        payload = {"title": "Reunião", "action_items": text}
    title, text = meeting_payload_to_text(payload)
    if not text:
        return {"queued": False, "reason": "Nenhum item de ação encontrado."}
    meeting = payload.get("meeting") if isinstance(payload.get("meeting"), dict) else payload
    external = str(meeting.get("id") or meeting.get("meeting_id") or meeting.get("uuid") or ingest.fingerprint(title, text))
    link = meeting.get("url") or meeting.get("link") or meeting.get("transcript_url")
    event = await ingest.queue_text(
        session, conn, source="MEETING", external_id=external, title=title, text=ingest.as_bullets(text),
        link=str(link)[:1000] if link else None,
    )
    await session.commit()
    if event is not None:
        from app.workers.tick import kick_imports

        background.add_task(kick_imports)
    return {"queued": event is not None}
