"""Incremental sync with Google (Drive changes, Calendar sync tokens, Gmail history).

Entry points:
- `sync_connection()`        — run after a push notification (webhook) or by the tick;
- `ensure_watches()`         — (re)create push channels; called on settings change and by the tick;
- `run_capture_maintenance()`— tick: renew expiring channels + safety/polling sync.

Every external item is recorded once in CaptureEvent, so overlapping syncs (webhook + tick)
never create the same task twice.
"""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.crypto import decrypt_secret, encrypt_secret, sha256_hex
from app.integrations.google import client as google
from app.integrations.google.client import GoogleApi, GoogleError
from app.models.capture import CaptureChannel, CaptureConnection
from app.services.capture import ingest
from app.services.capture.text import (
    MEETING_NAME,
    email_fields,
    meeting_action_section,
)

logger = logging.getLogger("pulse.capture.sync")

CHANNEL_TTL = timedelta(days=6)
RENEW_BEFORE = timedelta(hours=24)
GOOGLE_DOC = "application/vnd.google-apps.document"
TEXT_MIMES = ("text/plain", "text/markdown", "text/csv")
PDF = "application/pdf"


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class CaptureAuthError(Exception):
    """The Google authorization no longer works: the person must reconnect."""


async def access_token(session: AsyncSession, conn: CaptureConnection, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    expires = _aware(conn.google_access_expires_at)
    cached = decrypt_secret(conn.google_access_token_enc)
    if cached and expires and expires - _now() > timedelta(minutes=2):
        return cached
    refresh = decrypt_secret(conn.google_refresh_token_enc)
    if not refresh:
        conn.google_status, conn.google_error = "ERROR", "Reconecte sua conta Google."
        raise CaptureAuthError()
    try:
        tok = await google.refresh_access_token(settings.google_client_id, settings.google_client_secret, refresh)
    except GoogleError as exc:
        if exc.auth_revoked:
            conn.google_status = "ERROR"
            conn.google_error = "O acesso ao Google expirou ou foi revogado. Reconecte sua conta."
            raise CaptureAuthError() from exc
        raise
    conn.google_access_token_enc = encrypt_secret(tok["access_token"])
    conn.google_access_expires_at = _now() + timedelta(seconds=int(tok.get("expires_in", 3600)))
    if tok.get("refresh_token"):
        conn.google_refresh_token_enc = encrypt_secret(tok["refresh_token"])
    return tok["access_token"]


def webhook_address(settings: Settings, kind: str) -> str:
    return f"{settings.public_api_url.rstrip('/')}/webhooks/google/{kind}"


# ------------------------------------------------------------------------------ Gmail


async def _gmail_label_id(api: GoogleApi, name: str) -> str | None:
    target = name.strip().lower()
    for label in await api.gmail_labels():
        if label.get("name", "").strip().lower() == target or label.get("id", "").lower() == target:
            return label["id"]
    return None


async def setup_gmail(session: AsyncSession, conn: CaptureConnection, api: GoogleApi, settings: Settings) -> None:
    label_id = await _gmail_label_id(api, conn.gmail_label)
    if label_id is None:
        raise ValueError(f"O marcador “{conn.gmail_label}” não existe no Gmail. Crie-o no Gmail e tente de novo.")
    if label_id != conn.gmail_label_id:
        conn.gmail_history_id = None
    conn.gmail_label_id = label_id
    if settings.google_pubsub_topic:
        res = await api.gmail_watch(settings.google_pubsub_topic, label_id)
        conn.gmail_watch_expires_at = google.from_ms(res.get("expiration"))
        conn.gmail_history_id = conn.gmail_history_id or str(res.get("historyId"))
    if not conn.gmail_history_id:
        conn.gmail_history_id = str((await api.gmail_profile()).get("historyId"))


async def sync_gmail(session: AsyncSession, conn: CaptureConnection, api: GoogleApi, settings: Settings) -> int:
    if not conn.gmail_label_id or not conn.gmail_history_id:
        await setup_gmail(session, conn, api, settings)
        return 0  # baseline: only e-mails labelled from now on
    message_ids: list[str] = []
    page: str | None = None
    latest = conn.gmail_history_id
    try:
        while True:
            res = await api.gmail_history(conn.gmail_history_id, conn.gmail_label_id, page)
            latest = str(res.get("historyId") or latest)
            for h in res.get("history") or []:
                for entry in (h.get("labelsAdded") or []) + (h.get("messagesAdded") or []):
                    msg = entry.get("message") or {}
                    if conn.gmail_label_id in (msg.get("labelIds") or []) and msg.get("id") not in message_ids:
                        message_ids.append(msg["id"])
            page = res.get("nextPageToken")
            if not page or len(message_ids) >= settings.capture_max_events_per_sync:
                break
    except GoogleError as exc:
        if exc.status == 404:  # history too old: restart from now
            conn.gmail_history_id = str((await api.gmail_profile()).get("historyId"))
            return 0
        raise
    queued = 0
    ai = settings.import_external_ai_active
    for mid in message_ids[: settings.capture_max_events_per_sync]:
        msg = await api.gmail_message(mid)
        fields = email_fields(msg)
        link = f"https://mail.google.com/mail/u/0/#all/{msg.get('threadId') or mid}"
        detail = f"De: {fields['from']}" if fields["from"] else None
        ev = await ingest.queue_text(
            session, conn, source="GMAIL", external_id=mid, title=fields["subject"],
            text=ingest.gmail_import_text(fields, ai), link=link, fp=mid, extra={"detail": detail},
        )
        queued += ev is not None
    conn.gmail_history_id = latest
    return queued


# ------------------------------------------------------------------------------ Drive


def _drive_wanted(conn: CaptureConnection, f: dict) -> str | None:
    """'DRIVE' for files in the inbox folder, 'MEETING' for Meet notes/transcripts, else None."""
    if f.get("trashed") or f.get("mimeType") == "application/vnd.google-apps.folder":
        return None
    in_folder = bool(conn.drive_folder_id) and conn.drive_folder_id in (f.get("parents") or [])
    readable = f.get("mimeType") in (GOOGLE_DOC, PDF, *TEXT_MIMES)
    if conn.meet_notes_enabled and f.get("mimeType") == GOOGLE_DOC and MEETING_NAME.search(f.get("name") or ""):
        return "MEETING"
    if conn.drive_enabled and in_folder and readable:
        return "DRIVE"
    return None


async def _drive_text(api: GoogleApi, f: dict, settings: Settings) -> str:
    mime = f.get("mimeType")
    if mime == GOOGLE_DOC:
        return await api.drive_export_text(f["id"])
    raw = await api.drive_download(f["id"], settings.import_max_file_bytes)
    if mime == PDF:
        import asyncio

        from app.services.imports.extractors import PdfExtractor, serialize_text_document

        doc = await asyncio.to_thread(PdfExtractor(settings).extract, raw)
        return serialize_text_document(doc)[0]
    return raw.decode("utf-8", errors="replace")


async def sync_drive(session: AsyncSession, conn: CaptureConnection, api: GoogleApi, settings: Settings) -> int:
    if not conn.drive_page_token:
        conn.drive_page_token = await api.drive_start_page_token()
        return 0
    token = conn.drive_page_token
    wanted: dict[str, tuple[str, dict]] = {}
    while True:
        res = await api.drive_changes(token)
        for ch in res.get("changes") or []:
            f = ch.get("file") or {}
            if ch.get("removed") or not f:
                continue
            kind = _drive_wanted(conn, f)
            if kind:
                wanted[f["id"]] = (kind, f)  # keep only the latest version of each file
        if res.get("nextPageToken"):
            token = res["nextPageToken"]
            continue
        token = res.get("newStartPageToken") or token
        break

    queued = 0
    for file_id, (kind, f) in list(wanted.items())[: settings.capture_max_events_per_sync]:
        try:
            text = await _drive_text(api, f, settings)
        except Exception as exc:  # noqa: BLE001 — one unreadable file must not block the rest
            logger.info("Capture: could not read Drive file %s (%s)", file_id, type(exc).__name__)
            continue
        if kind == "MEETING":
            section = meeting_action_section(text)
            if section:
                text = ingest.as_bullets(section)
            elif not settings.import_external_ai_active:
                continue  # notes still being written (no "Próximas etapas" yet): wait for the next change
        ev = await ingest.queue_text(
            session, conn, source=kind, external_id=file_id, title=f.get("name") or "Documento",
            text=text, link=f.get("webViewLink"),
        )
        queued += ev is not None
    conn.drive_page_token = token
    return queued


# ---------------------------------------------------------------------------- Calendar


async def sync_calendar(session: AsyncSession, conn: CaptureConnection, api: GoogleApi, settings: Settings) -> int:
    initial = conn.calendar_sync_token is None
    page: str | None = None
    changed = 0
    sync_token = conn.calendar_sync_token
    while True:
        try:
            res = await api.calendar_events(conn.calendar_id, sync_token, page)
        except GoogleError as exc:
            if exc.status == 410:  # token expired: full resync (tasks are deduped by event id)
                sync_token, page, initial = None, None, True
                continue
            raise
        for ev in res.get("items") or []:
            outcome = await ingest.upsert_calendar_event(session, conn, ev, initial=initial)
            changed += outcome in ("created", "updated", "cancelled")
        page = res.get("nextPageToken")
        if not page:
            conn.calendar_sync_token = res.get("nextSyncToken") or conn.calendar_sync_token
            break
    return changed


# ---------------------------------------------------------------------------- channels


async def _stop_channel(api: GoogleApi | None, ch: CaptureChannel) -> None:
    if api is not None and ch.resource_id:
        try:
            if ch.kind in ("DRIVE", "CRONOGRAMA"):
                await api.drive_stop(ch.channel_id, ch.resource_id)
            else:
                await api.calendar_stop(ch.channel_id, ch.resource_id)
        except GoogleError:
            pass  # already expired on Google's side


async def _channels(session: AsyncSession, conn: CaptureConnection) -> list[CaptureChannel]:
    return list((await session.execute(select(CaptureChannel).where(CaptureChannel.connection_id == conn.id))).scalars())


def _wanted_kinds(conn: CaptureConnection, settings: Settings) -> set[str]:
    want: set[str] = set()
    if settings.capture_push_enabled:
        if conn.drive_enabled or conn.meet_notes_enabled:
            want.add("DRIVE")
        if conn.cronograma_enabled and conn.cronograma_file_id:
            want.add("CRONOGRAMA")  # watches the schedule file itself
        if conn.calendar_enabled:
            want.add("CALENDAR")
    return want


async def ensure_watches(
    session: AsyncSession, conn: CaptureConnection, api: GoogleApi, settings: Settings, *, force: bool = False
) -> None:
    """Keep exactly the push channels the enabled sources need, renewing those about to expire."""
    want = _wanted_kinds(conn, settings)
    now = _now()
    for ch in await _channels(session, conn):
        expiring = _aware(ch.expires_at) - now < RENEW_BEFORE
        if ch.kind not in want or expiring or force:
            await _stop_channel(api, ch)
            await session.delete(ch)
        else:
            want.discard(ch.kind)
    await session.flush()

    for kind in sorted(want):
        channel_id, token = ingest.new_channel_id(), secrets.token_urlsafe(32)
        if kind == "CRONOGRAMA":
            res = await api.drive_file_watch(
                conn.cronograma_file_id or "", channel_id, webhook_address(settings, "cronograma"), token, CHANNEL_TTL
            )
        elif kind == "DRIVE":
            if not conn.drive_page_token:
                conn.drive_page_token = await api.drive_start_page_token()
            res = await api.drive_watch(conn.drive_page_token, channel_id, webhook_address(settings, "drive"), token, CHANNEL_TTL)
        else:
            if conn.calendar_sync_token is None:
                await sync_calendar(session, conn, api, settings)  # baseline before watching
            res = await api.calendar_watch(conn.calendar_id, channel_id, webhook_address(settings, "calendar"), token, CHANNEL_TTL)
        session.add(
            CaptureChannel(
                connection_id=conn.id, kind=kind, channel_id=channel_id, resource_id=res.get("resourceId"),
                token_hash=sha256_hex(token),
                expires_at=google.from_ms(res.get("expiration")) or now + CHANNEL_TTL,
            )
        )
    if conn.gmail_enabled and settings.google_pubsub_topic:
        gexp = _aware(conn.gmail_watch_expires_at)
        if force or gexp is None or gexp - now < RENEW_BEFORE:
            await setup_gmail(session, conn, api, settings)
    await session.flush()


async def drop_channel(session: AsyncSession, conn: CaptureConnection, api: GoogleApi | None, kind: str) -> None:
    for ch in await _channels(session, conn):
        if ch.kind == kind:
            await _stop_channel(api, ch)
            await session.delete(ch)
    await session.flush()


async def stop_everything(session: AsyncSession, conn: CaptureConnection, api: GoogleApi | None) -> None:
    for ch in await _channels(session, conn):
        await _stop_channel(api, ch)
        await session.delete(ch)
    if api is not None and conn.gmail_watch_expires_at:
        try:
            await api.gmail_stop()
        except GoogleError:
            pass
    conn.gmail_watch_expires_at = None
    await session.flush()


# ------------------------------------------------------------------------------- sync


async def sync_connection(
    session: AsyncSession, conn: CaptureConnection, *, sources: set[str] | None = None, settings: Settings | None = None
) -> dict[str, int | str]:
    """Pull what changed in the enabled sources. Never raises for Google/network errors."""
    settings = settings or get_settings()
    result: dict[str, int | str] = {}
    if conn.google_status != "ACTIVE":
        return result
    try:
        api = GoogleApi(await access_token(session, conn, settings))
    except CaptureAuthError:
        return {"auth": "error"}
    except Exception:  # noqa: BLE001
        logger.exception("Capture: token refresh failed for connection %s", conn.id)
        return {"auth": "retry"}

    from app.services.capture.cronograma import sync_cronograma

    plan = [
        ("gmail", conn.gmail_enabled, sync_gmail),
        ("drive", conn.drive_enabled or conn.meet_notes_enabled, sync_drive),
        ("calendar", conn.calendar_enabled, sync_calendar),
        ("cronograma", conn.cronograma_enabled, sync_cronograma),
    ]
    for name, enabled, fn in plan:
        wanted = not sources or name in sources
        if not enabled or not wanted:
            continue
        try:
            async with session.begin_nested():
                result[name] = await fn(session, conn, api, settings)
        except ValueError as exc:  # configuration problem the person can fix
            conn.google_error = str(exc)[:500]
            result[name] = "config"
        except GoogleError as exc:
            if exc.auth_revoked or exc.status == 401:
                conn.google_status, conn.google_error = "ERROR", "Reconecte sua conta Google."
                return result | {name: "auth"}
            if exc.status == 403 and exc.reason in ("insufficientPermissions", "forbidden", "PERMISSION_DENIED"):
                conn.google_error = f"Permissão negada pelo Google para {name}. Reconecte e aceite todas as permissões."
            logger.info("Capture: %s sync for %s failed with HTTP %s", name, conn.id, exc.status)
            result[name] = f"error:{exc.status}"
        except Exception:  # noqa: BLE001
            logger.exception("Capture: %s sync failed for connection %s", name, conn.id)
            result[name] = "error"
    conn.last_sync_at = _now()
    if all(not str(v).startswith(("error", "config", "auth")) for v in result.values()):
        conn.google_error = None
    return result


async def _lock_connection(session: AsyncSession, conn_id: UUID) -> CaptureConnection | None:
    stmt = select(CaptureConnection).where(CaptureConnection.id == conn_id)
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    return (await session.execute(stmt)).scalar_one_or_none()


async def sync_by_id(conn_id: UUID, sources: set[str] | None = None) -> dict | None:
    """Background task after a webhook: own session, connection row locked while syncing."""
    from app.core.database import async_session_factory
    from app.workers.tick import kick_imports

    async with async_session_factory() as session:
        async with session.begin():
            conn = await _lock_connection(session, conn_id)
            if conn is None:
                return None  # another sync is running and will see the same changes
            result = await sync_connection(session, conn, sources=sources)
    if any(isinstance(v, int) and v > 0 for v in result.values()):
        await kick_imports()
    return result


async def run_capture_maintenance(session: AsyncSession, settings: Settings | None = None, now: datetime | None = None) -> dict:
    """Tick: renew push channels and poll sources that have no push (or are due a safety sync)."""
    settings = settings or get_settings()
    if not settings.google_capture_enabled:
        return {"enabled": False}
    now = now or _now()
    stats = {"synced": 0, "renewed": 0, "errors": 0}
    stmt = select(CaptureConnection).where(CaptureConnection.google_status == "ACTIVE")
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    conns = list((await session.execute(stmt.limit(50))).scalars())
    for conn in conns:
        if not (conn.gmail_enabled or conn.drive_enabled or conn.meet_notes_enabled or conn.calendar_enabled
                or conn.cronograma_enabled):
            continue
        has_push = settings.capture_push_enabled
        gmail_push = bool(settings.google_pubsub_topic)
        last = _aware(conn.last_sync_at)
        safety_due = last is None or now - last >= timedelta(minutes=settings.capture_safety_poll_minutes)
        polled: set[str] = set()
        if not has_push:
            polled |= {"drive", "calendar", "cronograma"}
        if not gmail_push:
            polled.add("gmail")
        if safety_due or polled:
            res = await sync_connection(session, conn, sources=None if safety_due else polled, settings=settings)
            stats["synced"] += 1
            stats["errors"] += any(str(v).startswith(("error", "auth")) for v in res.values())
        if conn.google_status == "ACTIVE" and (has_push or gmail_push) and await _needs_renewal(session, conn, settings, now):
            try:
                async with session.begin_nested():
                    api = GoogleApi(await access_token(session, conn, settings))
                    await ensure_watches(session, conn, api, settings)
                    stats["renewed"] += 1
            except Exception:  # noqa: BLE001
                logger.info("Capture: could not renew channels for %s", conn.id)
                stats["errors"] += 1
    return stats


async def _needs_renewal(session: AsyncSession, conn: CaptureConnection, settings: Settings, now: datetime) -> bool:
    want = _wanted_kinds(conn, settings)
    have = {ch.kind: _aware(ch.expires_at) for ch in await _channels(session, conn)}
    if set(have) != want or any(exp - now < RENEW_BEFORE for exp in have.values()):
        return True
    if conn.gmail_enabled and settings.google_pubsub_topic:
        gexp = _aware(conn.gmail_watch_expires_at)
        return gexp is None or gexp - now < RENEW_BEFORE
    return False
