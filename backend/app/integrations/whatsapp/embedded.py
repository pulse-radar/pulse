"""Embedded WhatsApp gateway: the API process itself holds a WhatsApp Web session.

Uses neonize (Python bindings for whatsmeow). This is the unofficial WhatsApp Web
protocol: free, but the paired number can be banned if it sends spam. Mitigations:
messages are throttled, only go to numbers that confirmed a code, and only carry
reminders the recipient opted into.

The session (device keys) is stored in PostgreSQL inside a private schema, so it
survives restarts/deploys on hosts without a persistent disk (Render free tier).
neonize is imported lazily: environments with WHATSAPP_PROVIDER=none never load it.
"""

from __future__ import annotations

import asyncio
import logging
import re
import sys
import time
import types
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from sqlalchemy import text

from app.core.config import Settings
from app.integrations.whatsapp.base import (
    InboundMedia,
    WhatsAppDeliveryResult,
    WhatsAppGateway,
    WhatsAppGatewayStatus,
    WhatsAppGroup,
    WhatsAppGroupError,
    is_group_jid,
)

INVITE_RE = re.compile(r"(?:https?://)?chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{10,40})")


def invite_code(invite: str) -> str:
    """Accept a full chat.whatsapp.com link or the bare code."""
    invite = invite.strip()
    m = INVITE_RE.search(invite)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9]{10,40}", invite):
        return invite
    raise WhatsAppGroupError("Link de convite do grupo inválido.")

logger = logging.getLogger("pulse.whatsapp")

CLIENT_ID = "pulse-whatsapp"
INBOUND_MAX_AGE_SECONDS = 24 * 3600

# (phone digits, message id, text, quoted message id, photo/document) -> reply text or None
InboundHandler = Callable[[str, str, str, str | None, "InboundMedia | None"], Awaitable[str | None]]
IMAGE_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/heic": ".heic", "image/gif": ".gif"}


def _media_part(msg):
    """(part, is_document) for a photo or document message, else (None, False)."""
    if msg.HasField("imageMessage"):
        return msg.imageMessage, False
    if msg.HasField("documentMessage"):
        return msg.documentMessage, True
    if msg.HasField("documentWithCaptionMessage") and msg.documentWithCaptionMessage.message.HasField("documentMessage"):
        return msg.documentWithCaptionMessage.message.documentMessage, True
    return None, False


def _ensure_magic_importable() -> None:
    """neonize imports python-magic (libmagic) for media MIME sniffing at import time.

    PULSE only sends text, so when the system library is missing we install a tiny
    stand-in instead of failing to start.
    """
    try:
        import magic  # noqa: F401
    except Exception:  # noqa: BLE001 — ImportError or OSError from the loader
        stub = types.ModuleType("magic")
        stub.from_buffer = lambda *_a, **_k: "application/octet-stream"  # type: ignore[attr-defined]
        stub.from_file = lambda *_a, **_k: "application/octet-stream"  # type: ignore[attr-defined]
        sys.modules["magic"] = stub
        logger.info("libmagic not available: using a stub (text-only messaging)")


class EmbeddedWhatsAppGateway(WhatsAppGateway):
    name = "embedded"

    def __init__(self, settings: Settings, engine=None) -> None:
        self.settings = settings
        self._engine = engine
        self._client = None
        self._state = "idle"
        self._qr: str | None = None
        self._qr_at: datetime | None = None
        self._phone: str | None = None
        self._last_error: str | None = None
        self._send_lock = asyncio.Lock()
        self._lifecycle_lock = asyncio.Lock()
        self._last_send = 0.0
        self._jid_cache: dict[str, object] = {}
        self.on_message: InboundHandler | None = None
        self._inbound_tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------------ status
    def status(self) -> WhatsAppGatewayStatus:
        state = self._state
        if state == "connected" and self._client is not None:
            try:
                if not self._client.is_connected:
                    state = "connecting"
            except Exception:  # noqa: BLE001
                pass
        return WhatsAppGatewayStatus(
            provider=self.name,
            state=state,
            qr=self._qr if state == "pairing" else None,
            qr_generated_at=self._qr_at if state == "pairing" else None,
            phone=self._phone,
            last_error=self._last_error,
        )

    # --------------------------------------------------------------- lifecycle
    def _get_engine(self):
        if self._engine is None:
            from app.core.database import engine

            self._engine = engine
        return self._engine

    async def _session_exists(self) -> bool:
        schema = self.settings.whatsapp_session_schema
        async with self._get_engine().connect() as conn:
            exists = await conn.scalar(
                text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"{schema}.whatsmeow_device"}
            )
            if not exists:
                return False
            return bool(await conn.scalar(text(f'SELECT count(*) FROM "{schema}".whatsmeow_device')))

    async def secure_stray_tables(self) -> int:
        """Defense in depth: lock any whatsmeow table that ended up in `public`."""
        async with self._get_engine().begin() as conn:
            rows = await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename LIKE 'whatsmeow%' AND NOT rowsecurity"
                )
            )
            names = [r[0] for r in rows]
            for name in names:
                await conn.execute(text(f'ALTER TABLE public."{name}" ENABLE ROW LEVEL SECURITY'))
        if names:
            logger.error("WhatsApp session tables were created in public; RLS enabled on %s", names)
        return len(names)

    async def start(self) -> None:
        """Reconnect a previously paired session; never starts pairing on its own."""
        try:
            if await self._session_exists():
                await self._connect()
            else:
                self._state = "idle"
        except Exception as exc:  # noqa: BLE001 — never crash the API because of WhatsApp
            self._state = "error"
            self._last_error = f"Falha ao iniciar: {exc}"[:300]
            logger.exception("WhatsApp gateway start failed")

    async def pair(self) -> None:
        """Start (or restart) pairing so a fresh QR code is produced."""
        if self._state == "connected":
            return
        await self._connect(force_new=True)

    async def _connect(self, force_new: bool = False) -> None:
        async with self._lifecycle_lock:
            if self._client is not None:
                if not force_new:
                    return
                await self._stop_client()
            _ensure_magic_importable()
            from neonize.aioze.client import NewAClient
            from neonize.aioze.events import (
                ConnectedEv,
                ConnectFailureEv,
                LoggedOutEv,
                MessageEv,
                PairStatusEv,
                StreamReplacedEv,
                TemporaryBanEv,
            )

            client = NewAClient(self.settings.whatsapp_session_dsn(), uuid=CLIENT_ID)

            @client.event.qr
            async def _on_qr(_c, data: bytes) -> None:
                self._qr = data.decode(errors="ignore")
                self._qr_at = datetime.now(UTC)
                self._state = "pairing"

            @client.event(PairStatusEv)
            async def _on_pair(_c, ev) -> None:
                if getattr(ev, "Error", ""):
                    self._last_error = f"Pareamento falhou: {ev.Error}"[:300]
                else:
                    self._state = "connecting"
                    self._qr = None

            @client.event(ConnectedEv)
            async def _on_connected(c, _ev) -> None:
                self._state = "connected"
                self._qr = None
                self._last_error = None
                try:
                    me = await c.get_me()
                    self._phone = me.JID.User or None
                except Exception:  # noqa: BLE001
                    pass
                logger.info("WhatsApp connected")
                try:
                    await self.secure_stray_tables()
                except Exception:  # noqa: BLE001
                    logger.exception("Could not verify WhatsApp session tables")

            @client.event(LoggedOutEv)
            async def _on_logged_out(_c, _ev) -> None:
                self._state = "logged_out"
                self._phone = None
                self._last_error = "O número foi desconectado pelo celular. Conecte novamente."
                logger.warning("WhatsApp logged out")

            @client.event(StreamReplacedEv)
            async def _on_replaced(_c, _ev) -> None:
                self._state = "error"
                self._last_error = "Sessão aberta em outro servidor."

            @client.event(TemporaryBanEv)
            async def _on_ban(_c, ev) -> None:
                self._state = "error"
                self._last_error = f"Número temporariamente bloqueado pelo WhatsApp: {ev}"[:300]
                logger.error("WhatsApp temporary ban: %s", ev)

            @client.event(MessageEv)
            async def _on_message(c, ev) -> None:
                try:
                    await self._accept_inbound(c, ev)
                except Exception:  # noqa: BLE001 — a bad message must never break the session
                    logger.exception("Failed to handle inbound WhatsApp message")

            @client.event(ConnectFailureEv)
            async def _on_fail(_c, ev) -> None:
                self._last_error = f"Falha de conexão: {ev}"[:300]

            self._client = client
            self._jid_cache.clear()
            self._state = "connecting"
            self._last_error = None
            await client.connect()

    async def _stop_client(self) -> None:
        client, self._client = self._client, None
        if client is None:
            return
        try:
            await client.disconnect()
        except Exception:  # noqa: BLE001
            pass
        try:
            await client.stop()
        except Exception:  # noqa: BLE001
            pass

    async def logout(self) -> None:
        async with self._lifecycle_lock:
            if self._client is not None:
                try:
                    await self._client.logout()
                except Exception:  # noqa: BLE001
                    logger.exception("WhatsApp logout failed")
                await self._stop_client()
            self._state = "idle"
            self._phone = None
            self._qr = None

    async def shutdown(self) -> None:
        async with self._lifecycle_lock:
            await self._stop_client()

    # ----------------------------------------------------------------- sending
    async def send_text(self, phone: str, text_: str) -> WhatsAppDeliveryResult:
        client = self._client
        if client is None or self._state != "connected":
            return WhatsAppDeliveryResult(False, self.name, error="WhatsApp não está conectado.")
        async with self._send_lock:
            wait = self.settings.whatsapp_min_send_interval_seconds - (time.monotonic() - self._last_send)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                jid = self._jid_cache.get(phone)
                if jid is None and is_group_jid(phone):
                    from neonize.utils.jid import build_jid

                    jid = build_jid(phone.split("@", 1)[0], "g.us")
                    self._jid_cache[phone] = jid
                if jid is None:
                    found = await client.is_on_whatsapp(phone)
                    match = next((r for r in found if r.IsIn), None)
                    if match is None:
                        return WhatsAppDeliveryResult(
                            False, self.name, error="Este número não tem WhatsApp.", retryable=False
                        )
                    jid = match.JID
                    self._jid_cache[phone] = jid
                resp = await client.send_message(jid, text_)
                return WhatsAppDeliveryResult(True, self.name, external_message_id=getattr(resp, "ID", None))
            except Exception as exc:  # noqa: BLE001
                logger.warning("WhatsApp send failed: %s", exc)
                return WhatsAppDeliveryResult(False, self.name, error=str(exc)[:300])
            finally:
                self._last_send = time.monotonic()

    # ----------------------------------------------------------------- inbound
    @staticmethod
    async def _sender_phone(client, src) -> str | None:
        sender = src.Sender
        if sender.Server == "s.whatsapp.net" and sender.User:
            return sender.User
        alt = src.SenderAlt
        if alt.Server == "s.whatsapp.net" and alt.User:
            return alt.User
        if sender.Server == "lid":
            try:
                pn = await client.get_pn_from_lid(sender)
                return pn.User or None
            except Exception:  # noqa: BLE001
                return None
        return None

    async def _accept_inbound(self, client, ev) -> None:
        if self.on_message is None:
            return
        info = ev.Info
        src = info.MessageSource
        if src.IsFromMe or src.IsGroup or src.Chat.Server not in ("s.whatsapp.net", "lid"):
            return
        if getattr(ev, "IsEdit", False):
            return
        ts = float(info.Timestamp or 0)
        if ts > 1e12:  # milliseconds
            ts /= 1000
        if ts and time.time() - ts > INBOUND_MAX_AGE_SECONDS:
            return
        msg = ev.Message
        text_ = msg.conversation or msg.extendedTextMessage.text or ""
        quoted = msg.extendedTextMessage.contextInfo.stanzaID or None
        part, is_doc = _media_part(msg)
        if part is not None:
            text_ = part.caption or text_
            quoted = part.contextInfo.stanzaID or quoted
        phone = await self._sender_phone(client, src)
        if not phone:
            return
        media_msg = (msg, part, is_doc, info.ID) if part is not None else None
        task = asyncio.create_task(self._dispatch_inbound(phone, info.ID, text_, src.Chat, quoted, media_msg))
        self._inbound_tasks.add(task)
        task.add_done_callback(self._inbound_tasks.discard)

    async def _download_media(self, media_msg) -> InboundMedia:
        msg, part, is_doc, message_id = media_msg
        if is_doc:
            name = part.fileName or part.title or f"documento-whatsapp-{message_id[:8]}"
        else:
            name = f"foto-whatsapp-{message_id[:8]}{IMAGE_EXT.get(part.mimetype.split(';')[0], '.jpg')}"
        if int(part.fileLength or 0) > self.settings.attachment_max_bytes:
            return InboundMedia(filename=name, content=None, too_large=True)
        try:
            content = await self._client.download_any(msg) if self._client is not None else None
        except Exception:  # noqa: BLE001
            logger.warning("WhatsApp media download failed")
            content = None
        return InboundMedia(filename=name, content=content or None)

    async def _dispatch_inbound(
        self, phone: str, message_id: str, text_: str, chat_jid, quoted: str | None, media_msg=None
    ) -> None:
        try:
            media = await self._download_media(media_msg) if media_msg is not None else None
            reply = await self.on_message(phone, message_id, text_, quoted, media) if self.on_message else None
        except Exception:  # noqa: BLE001
            logger.exception("Inbound WhatsApp handler failed")
            reply = "Não consegui registrar agora. Tente de novo em instantes."
        if reply:
            await self._send_raw(chat_jid, reply)

    async def _send_raw(self, jid, text_: str) -> None:
        client = self._client
        if client is None:
            return
        async with self._send_lock:
            wait = self.settings.whatsapp_min_send_interval_seconds - (time.monotonic() - self._last_send)
            if wait > 0:
                await asyncio.sleep(min(wait, 2.0))  # replies are 1:1 answers: keep them snappy
            try:
                await client.send_message(jid, text_)
            except Exception:  # noqa: BLE001
                logger.warning("WhatsApp reply failed")
            finally:
                self._last_send = time.monotonic()

    # ------------------------------------------------------------------ groups
    async def join_group(self, invite: str) -> WhatsAppGroup:
        client = self._client
        if client is None or self._state != "connected":
            raise WhatsAppGroupError("O WhatsApp do PULSE não está conectado.")
        code = invite_code(invite)
        try:
            info = await client.get_group_info_from_link(code)
        except Exception as exc:  # noqa: BLE001
            raise WhatsAppGroupError("Link de convite inválido ou revogado.") from exc
        jid_str = f"{info.JID.User}@g.us"
        name = (info.GroupName.Name or "Grupo").strip()[:200]
        try:
            await client.join_group_with_link(code)
        except Exception as exc:  # noqa: BLE001
            text_ = str(exc).lower()
            if "already" in text_ or "conflict" in text_ or "409" in text_:
                pass  # the PULSE number is already in the group
            elif "approval" in text_ or "pending" in text_:
                raise WhatsAppGroupError(
                    "O grupo exige aprovação de entrada. Aprove o número do PULSE no grupo e tente de novo."
                ) from exc
            else:
                raise WhatsAppGroupError(f"Não foi possível entrar no grupo: {exc}"[:300]) from exc
        return WhatsAppGroup(jid=jid_str, name=name)

    async def leave_group(self, jid: str) -> None:
        client = self._client
        if client is None or self._state != "connected" or not is_group_jid(jid):
            return
        from neonize.utils.jid import build_jid

        try:
            await client.leave_group(build_jid(jid.split("@", 1)[0], "g.us"))
        except Exception:  # noqa: BLE001
            logger.warning("Could not leave WhatsApp group")
