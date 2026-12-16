"""Automatic capture: Google OAuth, Gmail / Drive / Agenda sync, meeting webhook, renewals.

Google is simulated by `FakeGoogle` (httpx.MockTransport): no network is used.
"""

import base64
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.integrations.google import client as google
from app.models.capture import CaptureChannel, CaptureConnection, CaptureEvent
from app.models.imports import ImportJob
from app.models.notification import Notification
from app.models.project import Project
from app.models.task import Task, TaskAssignee, TaskLabel, TaskLabelAssignment
from app.services.capture import sync
from app.services.capture.cronograma import parse_alertas_csv, parse_json
from app.services.capture.text import email_fields, html_to_text, meeting_action_section, meeting_payload_to_text
from app.workers.import_worker import process_pending_imports
from tests.test_whatsapp import _h, _register


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


class FakeGoogle:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.labels = [{"id": "Label_7", "name": "PULSE"}, {"id": "INBOX", "name": "INBOX"}]
        self.history: list[dict] = []
        self.messages: dict[str, dict] = {}
        self.drive_changes: list[dict] = []
        self.drive_docs: dict[str, str] = {}
        self.folders = {"FOLDER_123456789": {"id": "FOLDER_123456789", "name": "Entrada PULSE",
                                             "mimeType": "application/vnd.google-apps.folder"}}
        self.events: list[dict] = []
        self.files: dict[str, dict] = {}
        self.media: dict[str, bytes] = {}
        self.downloads = 0
        self.watches: list[dict] = []
        self.stopped: list[str] = []
        self.refresh_fails = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        url, path, m = request.url, request.url.path, request.method
        self.calls.append(f"{m} {url.host}{path}")
        if url.host == "oauth2.googleapis.com" and path == "/token":
            form = parse_qs(request.content.decode())
            if form.get("grant_type") == ["refresh_token"] and self.refresh_fails:
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token revoked"})
            body = {"access_token": "at-" + form["grant_type"][0], "expires_in": 3600,
                    "scope": " ".join(google.SCOPES)}
            if form.get("grant_type") == ["authorization_code"]:
                body["refresh_token"] = "rt-secret-value"
            return httpx.Response(200, json=body)
        if path == "/revoke":
            return httpx.Response(200)
        if path == "/v1/userinfo":
            return httpx.Response(200, json={"email": "ana@gmail.com"})
        # Gmail
        if path.endswith("/users/me/labels"):
            return httpx.Response(200, json={"labels": self.labels})
        if path.endswith("/users/me/profile"):
            return httpx.Response(200, json={"historyId": "100"})
        if path.endswith("/users/me/watch"):
            self.watches.append({"kind": "gmail", **json.loads(request.content)})
            return httpx.Response(200, json={"historyId": "100", "expiration": str(int((datetime.now(UTC) + timedelta(days=7)).timestamp() * 1000))})
        if path.endswith("/users/me/stop"):
            return httpx.Response(204)
        if path.endswith("/users/me/history"):
            return httpx.Response(200, json={"history": self.history, "historyId": "200"})
        if "/users/me/messages/" in path:
            return httpx.Response(200, json=self.messages[path.rsplit("/", 1)[1]])
        # Drive
        if path == "/drive/v3/changes/startPageToken":
            return httpx.Response(200, json={"startPageToken": "p1"})
        if path == "/drive/v3/changes":
            changes, self.drive_changes = self.drive_changes, []
            return httpx.Response(200, json={"changes": changes, "newStartPageToken": "p2"})
        if path == "/drive/v3/changes/watch":
            body = json.loads(request.content)
            self.watches.append({"kind": "drive", **body})
            return httpx.Response(200, json={"resourceId": "res-drive", "expiration": str(body["expiration"])})
        if path.endswith("/channels/stop"):
            self.stopped.append(json.loads(request.content)["id"])
            return httpx.Response(204)
        if path.startswith("/drive/v3/files/") and path.endswith("/watch"):
            body = json.loads(request.content)
            self.watches.append({"kind": "file", **body})
            return httpx.Response(200, json={"resourceId": "res-file", "expiration": str(body["expiration"])})
        if path.startswith("/drive/v3/files/") and url.params.get("alt") == "media":
            self.downloads += 1
            return httpx.Response(200, content=self.media[path.split("/")[4]])
        if path.startswith("/drive/v3/files/") and path.split("/")[4] in self.files:
            return httpx.Response(200, json=self.files[path.split("/")[4]])
        if path.startswith("/drive/v3/files/") and path.endswith("/export"):
            return httpx.Response(200, content=self.drive_docs[path.split("/")[4]].encode())
        if path.startswith("/drive/v3/files/"):
            fid = path.split("/")[4]
            if fid in self.folders:
                return httpx.Response(200, json=self.folders[fid])
            return httpx.Response(404, json={"error": {"code": 404, "message": "File not found"}})
        # Calendar
        if path.endswith("/events/watch"):
            body = json.loads(request.content)
            self.watches.append({"kind": "calendar", **body})
            exp = int((datetime.now(UTC) + timedelta(days=6)).timestamp() * 1000)
            return httpx.Response(200, json={"resourceId": "res-cal", "expiration": str(exp)})
        if path.endswith("/events"):
            items, self.events = self.events, []
            return httpx.Response(200, json={"items": items, "nextSyncToken": "sync-2"})
        return httpx.Response(404, json={"error": {"code": 404, "message": f"unexpected {m} {path}"}})


@pytest_asyncio.fixture
async def fake_google(monkeypatch):
    fake = FakeGoogle()
    google.set_transport(httpx.MockTransport(fake.handler))
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "cid.apps.googleusercontent.com")
    monkeypatch.setattr(s, "google_client_secret", "csecret")
    monkeypatch.setattr(s, "google_oauth_redirect_uri", "https://api.pulse.test/api/v1/capture/google/callback")
    monkeypatch.setattr(s, "frontend_url", "https://app.pulse.test")
    monkeypatch.setattr(s, "public_api_url", "")
    monkeypatch.setattr(s, "google_pubsub_topic", "")
    monkeypatch.setattr(s, "import_inline_processing", False)
    yield fake
    google.set_transport(None)


async def _connected(client: AsyncClient, email: str = "cap@pulse.dev") -> dict:
    tokens = await _register(client, email, f"Org {email}")
    res = await client.post("/api/v1/capture/google/connect", headers=_h(tokens))
    assert res.status_code == 200, res.text
    q = parse_qs(urlparse(res.json()["url"]).query)
    assert "https://www.googleapis.com/auth/gmail.readonly" in q["scope"][0] and q["access_type"] == ["offline"]
    assert q["prompt"] == ["select_account consent"] and "login_hint" not in q  # lets the person pick any account
    cb_url, params = "/api/v1/capture/google/callback", {"code": "c0de", "state": q["state"][0]}
    # Without the PULSE session of the same person, the consent is refused (link forwarding attack).
    anonymous = await client.get(cb_url, params=params)
    assert "captura=erro" in anonymous.headers["location"]
    client.cookies.set("pulse_access_token", tokens["access_token"])
    cb = await client.get(cb_url, params=params)
    client.cookies.clear()
    assert cb.status_code == 302 and cb.headers["location"].startswith("https://app.pulse.test/profile?captura=conectada")
    return tokens


async def _conn(db: AsyncSession) -> CaptureConnection:
    return (await db.execute(select(CaptureConnection))).scalar_one()


async def _drain(db: AsyncSession) -> None:
    await process_pending_imports(db, ai_provider=None)


# ------------------------------------------------------------------------------------ text


def test_email_and_meeting_text_helpers() -> None:
    html = "<html><style>p{}</style><p>Oi time,</p><ul><li>Revisar contrato</li><li>Enviar NF</li></ul>" \
           "<p>Em seg, 14 de dez. de 2026, Bob escreveu:</p><p>antigo</p></html>"
    assert "• Revisar contrato" in html_to_text(html)
    msg = {"payload": {"mimeType": "multipart/alternative", "headers": [{"name": "Subject", "value": "Pedido 55"}],
                       "parts": [{"mimeType": "text/html", "body": {"data": _b64(html)}}]}}
    fields = email_fields(msg)
    assert fields["subject"] == "Pedido 55" and "antigo" not in fields["body"]

    notes = "Resumo\nFalamos do orçamento.\n\nPróximas etapas\n[Ana Souza] Enviar proposta até 20/12\nRevisar cronograma\n\nDetalhes\nblá"
    assert meeting_action_section(notes) == "[Ana Souza] Enviar proposta até 20/12\nRevisar cronograma"
    title, text = meeting_payload_to_text(
        {"meeting": {"title": "Kickoff", "action_items": [{"text": "Mandar ata", "assignee": "Bia", "due": "sexta"}]}}
    )
    assert title == "Kickoff" and text == "- Mandar ata @Bia até sexta"


# ----------------------------------------------------------------------------------- oauth


@pytest.mark.asyncio
async def test_connect_stores_encrypted_tokens_and_disconnect(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    conn = await _conn(db_session)
    assert conn.google_status == "ACTIVE" and conn.google_email == "ana@gmail.com"
    assert "rt-secret-value" not in (conn.google_refresh_token_enc or "")  # never stored in clear text

    status = (await client.get("/api/v1/capture", headers=_h(tokens))).json()
    assert status["connected"] and status["google_available"] and not status["realtime_drive_calendar"]

    bad = await client.get("/api/v1/capture/google/callback", params={"code": "x", "state": "forged"})
    assert "captura=erro" in bad.headers["location"]

    # Another PULSE user cannot finish a consent started by someone else.
    connect = await client.post("/api/v1/capture/google/connect", headers=_h(tokens))
    state = parse_qs(urlparse(connect.json()["url"]).query)["state"][0]
    other = await _register(client, "intruso@pulse.dev", "Org intruso")
    client.cookies.set("pulse_access_token", other["access_token"])
    hijack = await client.get("/api/v1/capture/google/callback", params={"code": "c0de", "state": state})
    client.cookies.clear()
    assert "captura=erro" in hijack.headers["location"]
    assert len((await db_session.execute(select(CaptureConnection))).scalars().all()) == 1

    assert (await client.delete("/api/v1/capture/google", headers=_h(tokens))).status_code == 204
    await db_session.refresh(conn)
    assert conn.google_status == "DISCONNECTED" and conn.google_refresh_token_enc is None
    assert any(c.endswith("/revoke") for c in fake_google.calls)


@pytest.mark.asyncio
async def test_sources_require_connection(client: AsyncClient, fake_google) -> None:
    tokens = await _register(client, "noconn@pulse.dev", "Org noconn")
    res = await client.put("/api/v1/capture/settings", json={"gmail_enabled": True}, headers=_h(tokens))
    assert res.status_code == 400 and res.json()["code"] == "GOOGLE_NOT_CONNECTED"


# ------------------------------------------------------------------------------------ gmail


def _gmail_message(mid: str, subject: str, body: str) -> dict:
    return {
        "id": mid, "threadId": f"t-{mid}", "labelIds": ["Label_7"], "snippet": body[:40],
        "payload": {"mimeType": "text/plain", "headers": [{"name": "Subject", "value": subject},
                                                          {"name": "From", "value": "Cliente <c@x.com>"}],
                    "body": {"data": _b64(body)}},
    }


@pytest.mark.asyncio
async def test_labelled_email_becomes_task_once(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    res = await client.put("/api/v1/capture/settings", json={"gmail_enabled": True, "gmail_label": "pulse"}, headers=_h(tokens))
    assert res.status_code == 200, res.text
    conn = await _conn(db_session)
    assert conn.gmail_label_id == "Label_7" and conn.gmail_history_id == "100"

    fake_google.messages["m1"] = _gmail_message(
        "m1", "Enviar orçamento revisado até 22/12", "Oi Ana,\nSegue o pedido.\n- conferir valores\n- anexar NF\nAbs"
    )
    fake_google.history = [{"labelsAdded": [{"message": {"id": "m1", "labelIds": ["Label_7", "INBOX"]}}]}]
    assert (await sync.sync_connection(db_session, conn))["gmail"] == 1
    await _drain(db_session)

    task = (await db_session.execute(select(Task))).scalar_one()
    assert task.title.startswith("Enviar orçamento revisado")
    assert task.due_at is not None and "Capturada automaticamente — Gmail" in task.description
    assert "mail.google.com" in task.description
    assignee = (await db_session.execute(select(TaskAssignee.user_id))).scalar_one()
    assert assignee == conn.user_id
    ev = (await db_session.execute(select(CaptureEvent))).scalar_one()
    assert ev.status == "CREATED" and ev.task_id == task.id

    # The same history arriving again (webhook + tick overlap) creates nothing new.
    fake_google.history = [{"labelsAdded": [{"message": {"id": "m1", "labelIds": ["Label_7"]}}]}]
    assert (await sync.sync_connection(db_session, conn))["gmail"] == 0
    assert len((await db_session.execute(select(Task))).scalars().all()) == 1


@pytest.mark.asyncio
async def test_review_mode_waits_for_confirmation(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    await client.put("/api/v1/capture/settings", json={"gmail_enabled": True, "mode": "REVIEW"}, headers=_h(tokens))
    conn = await _conn(db_session)
    fake_google.messages["m2"] = _gmail_message("m2", "Agendar visita técnica", "Pode ser semana que vem.")
    fake_google.history = [{"messagesAdded": [{"message": {"id": "m2", "labelIds": ["Label_7"]}}]}]
    await sync.sync_connection(db_session, conn)
    await _drain(db_session)

    assert (await db_session.execute(select(Task))).first() is None
    job = (await db_session.execute(select(ImportJob))).scalar_one()
    assert job.source_type == "GMAIL" and job.status in ("READY_TO_IMPORT", "REVIEW_REQUIRED")
    note = (await db_session.execute(select(Notification))).scalars().all()
    assert any(n.type == "CAPTURE_REVIEW" for n in note)
    # Review happens in the existing "Importar tarefas" screen.
    confirm = await client.post(f"/api/v1/imports/{job.id}/confirm", json={"idempotency_key": "k-review-1"}, headers=_h(tokens))
    assert confirm.status_code == 200, confirm.text
    assert (await db_session.execute(select(Task))).scalar_one().title.startswith("Agendar visita")


# ------------------------------------------------------------------------------------ drive


@pytest.mark.asyncio
async def test_drive_folder_and_meet_notes(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    res = await client.put(
        "/api/v1/capture/settings",
        json={"drive_folder": "https://drive.google.com/drive/folders/FOLDER_123456789?usp=sharing",
              "drive_enabled": True, "meet_notes_enabled": True},
        headers=_h(tokens),
    )
    assert res.status_code == 200, res.text
    assert res.json()["drive_folder_name"] == "Entrada PULSE"
    conn = await _conn(db_session)
    assert conn.drive_page_token == "p1"

    doc = "application/vnd.google-apps.document"
    fake_google.drive_docs = {
        "d1": "Checklist da obra\n- Comprar cimento até 18/12\n- Contratar pedreiro",
        "d2": "Resumo\nReunião boa.\n\nPróximas etapas\nLigar para o fornecedor de vidro\nRevisar contrato do cliente\n\nDetalhes\n...",
        "d3": "Lista pessoal qualquer",
    }
    fake_google.drive_changes = [
        {"fileId": "d1", "file": {"id": "d1", "name": "Obra", "mimeType": doc, "parents": ["FOLDER_123456789"],
                                  "webViewLink": "https://docs.google.com/d1"}},
        {"fileId": "d2", "file": {"id": "d2", "name": "Kickoff – Anotações do Gemini", "mimeType": doc,
                                  "parents": ["MEET"], "webViewLink": "https://docs.google.com/d2"}},
        {"fileId": "d3", "file": {"id": "d3", "name": "Outro", "mimeType": doc, "parents": ["ELSEWHERE"]}},
    ]
    assert (await sync.sync_connection(db_session, conn))["drive"] == 2
    await _drain(db_session)
    titles = sorted(t.title for t in (await db_session.execute(select(Task))).scalars())
    assert titles == ["Comprar cimento", "Contratar pedreiro", "Ligar para o fornecedor de vidro", "Revisar contrato do cliente"]
    assert conn.drive_page_token == "p2"


# --------------------------------------------------------------------------------- calendar


@pytest.mark.asyncio
async def test_calendar_events_follow_changes(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    now = datetime.now(UTC).replace(microsecond=0)
    soon, far = now + timedelta(days=2), now + timedelta(days=60)
    fake_google.events = [
        {"id": "e1", "status": "confirmed", "summary": "Visita ao cliente", "location": "Rua A, 10",
         "start": {"dateTime": _iso(soon)}, "end": {"dateTime": _iso(soon + timedelta(hours=1))},
         "htmlLink": "https://calendar.google.com/e1"},
        {"id": "e2", "status": "confirmed", "summary": "Congresso", "start": {"dateTime": _iso(far)},
         "end": {"dateTime": _iso(far + timedelta(hours=1))}},
        {"id": "e3", "status": "confirmed", "summary": "Recusado",
         "attendees": [{"self": True, "responseStatus": "declined"}],
         "start": {"dateTime": _iso(soon)}, "end": {"dateTime": _iso(soon + timedelta(hours=1))}},
    ]
    res = await client.put("/api/v1/capture/settings", json={"calendar_enabled": True}, headers=_h(tokens))
    assert res.status_code == 200, res.text
    task = (await db_session.execute(select(Task))).scalar_one()  # only the next 2 weeks right after connecting
    assert task.title == "Visita ao cliente" and "📍 Rua A, 10" in task.description
    assert task.due_at.replace(tzinfo=UTC) == soon

    conn = await _conn(db_session)
    moved = soon + timedelta(days=1)
    fake_google.events = [{"id": "e1", "status": "confirmed", "summary": "Visita ao cliente", "location": "Rua A, 10",
                           "start": {"dateTime": _iso(moved)}, "end": {"dateTime": _iso(moved + timedelta(hours=1))}},
                          {"id": "e2", "status": "confirmed", "summary": "Congresso", "start": {"dateTime": _iso(far)},
                           "end": {"dateTime": _iso(far + timedelta(hours=1))}}]
    assert (await sync.sync_connection(db_session, conn))["calendar"] == 2  # e1 moved, e2 now captured
    await db_session.refresh(task)
    assert task.due_at.replace(tzinfo=UTC) == moved

    fake_google.events = [{"id": "e1", "status": "cancelled"}]
    await sync.sync_connection(db_session, conn)
    await db_session.refresh(task)
    assert task.status == "CANCELLED"

    # A task the person deleted in PULSE is not brought back when its event changes.
    congresso = (await db_session.execute(select(Task).where(Task.title == "Congresso"))).scalar_one()
    await client.delete(f"/api/v1/tasks/{congresso.id}", headers=_h(tokens))
    later = far + timedelta(days=1)
    fake_google.events = [{"id": "e2", "status": "confirmed", "summary": "Congresso", "start": {"dateTime": _iso(later)},
                           "end": {"dateTime": _iso(later + timedelta(hours=1))}}]
    await sync.sync_connection(db_session, conn)
    assert (await db_session.execute(select(Task).where(Task.title == "Congresso"))).first() is None


# ------------------------------------------------------------------------- push + webhooks


@pytest.mark.asyncio
async def test_push_channels_webhooks_and_renewal(client: AsyncClient, db_session: AsyncSession, fake_google, monkeypatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "public_api_url", "https://api.pulse.test")
    monkeypatch.setattr(s, "google_pubsub_topic", "projects/p/topics/gmail")
    monkeypatch.setattr(s, "google_pubsub_verification_token", "pubsub-tok")
    scheduled: list[tuple] = []

    async def fake_sync_by_id(conn_id, sources=None):
        scheduled.append((conn_id, sources))

    monkeypatch.setattr(sync, "sync_by_id", fake_sync_by_id)

    tokens = await _connected(client)
    res = await client.put(
        "/api/v1/capture/settings",
        json={"calendar_enabled": True, "drive_folder": "FOLDER_123456789", "drive_enabled": True, "gmail_enabled": True},
        headers=_h(tokens),
    )
    assert res.status_code == 200, res.text
    assert res.json()["realtime_gmail"] is True
    kinds = sorted(w["kind"] for w in fake_google.watches)
    assert kinds == ["calendar", "drive", "gmail"]
    drive_watch = next(w for w in fake_google.watches if w["kind"] == "drive")
    assert drive_watch["address"] == "https://api.pulse.test/webhooks/google/drive"
    conn = await _conn(db_session)

    hdr = {"X-Goog-Channel-ID": drive_watch["id"], "X-Goog-Resource-State": "change"}
    assert (await client.post("/webhooks/google/drive", headers={**hdr, "X-Goog-Channel-Token": "nope"})).status_code == 401
    ok = await client.post("/webhooks/google/drive", headers={**hdr, "X-Goog-Channel-Token": drive_watch["token"]})
    assert ok.status_code == 200 and scheduled[-1] == (conn.id, {"drive"})
    sync_hs = await client.post(
        "/webhooks/google/drive",
        headers={**hdr, "X-Goog-Resource-State": "sync", "X-Goog-Channel-Token": drive_watch["token"]},
    )
    assert sync_hs.status_code == 200 and len(scheduled) == 1  # handshake does not sync

    data = base64.b64encode(json.dumps({"emailAddress": "ANA@gmail.com", "historyId": 300}).encode()).decode()
    envelope = {"message": {"data": data, "messageId": "1"}, "subscription": "s"}
    assert (await client.post("/webhooks/google/gmail?token=bad", json=envelope)).status_code == 401
    assert (await client.post("/webhooks/google/gmail?token=pubsub-tok", json=envelope)).status_code == 204
    assert scheduled[-1] == (conn.id, {"gmail"})

    # Tick: a channel about to expire is replaced (old one stopped on Google's side).
    ch = (await db_session.execute(select(CaptureChannel).where(CaptureChannel.kind == "DRIVE"))).scalar_one()
    old_id = ch.channel_id
    ch.expires_at = datetime.now(UTC) + timedelta(hours=2)
    await db_session.flush()
    stats = await sync.run_capture_maintenance(db_session)
    assert stats["renewed"] == 1 and old_id in fake_google.stopped
    new = (await db_session.execute(select(CaptureChannel).where(CaptureChannel.kind == "DRIVE"))).scalar_one()
    assert new.channel_id != old_id


@pytest.mark.asyncio
async def test_revoked_google_access_marks_connection(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    await client.put("/api/v1/capture/settings", json={"gmail_enabled": True}, headers=_h(tokens))
    conn = await _conn(db_session)
    conn.google_access_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    fake_google.refresh_fails = True
    assert await sync.sync_connection(db_session, conn) == {"auth": "error"}
    assert conn.google_status == "ERROR" and "Reconecte" in conn.google_error


# -------------------------------------------------------------------------------- meetings


@pytest.mark.asyncio
async def test_meeting_webhook(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _register(client, "meet@pulse.dev", "Org meet")
    status = (await client.post("/api/v1/capture/meetings/link", headers=_h(tokens))).json()
    url = status["meeting_webhook_url"]
    assert status["meeting_webhook_active"] and "/webhooks/meetings/" in url
    path = urlparse(url).path

    assert (await client.post("/webhooks/meetings/wrong-token", json={})).status_code == 404
    body = {"meeting": {"id": "zoom-99", "title": "Alinhamento semanal",
                        "action_items": ["Enviar relatório de vendas até 18/12", {"text": "Atualizar planilha de custos"}]}}
    res = await client.post(path, json=body)
    assert res.status_code == 202 and res.json() == {"queued": True}
    assert (await client.post(path, json=body)).json() == {"queued": False}  # same meeting again
    await _drain(db_session)
    titles = sorted(t.title for t in (await db_session.execute(select(Task))).scalars())
    assert titles == ["Atualizar planilha de custos", "Enviar relatório de vendas"]

    plain = await client.post(path, content="- Pagar fornecedor amanhã".encode(), headers={"Content-Type": "text/plain"})
    assert plain.json() == {"queued": True}

    assert (await client.delete("/api/v1/capture/meetings/link", headers=_h(tokens))).status_code == 204
    assert (await client.post(path, json=body)).status_code == 404


# ------------------------------------------------------------------------------ cronogramas

CRONO_ID = "18oBO0e65W3igOJaADrnTuI1dDq0I3pMf"


def _cronograma(today, *, moved: bool = False, removed: bool = False) -> bytes:
    d = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    alece = [
        ["Publicação do edital de abertura", d(-40), d(-40), "Publicação"],            # past: ignored
        ["Período para envio da documentação da prova de títulos", d(-1), d(1), ""],   # ongoing
        ["Publicação do resultado preliminar da prova discursiva", d(5 if moved else 3), d(5 if moved else 3), "Preliminar"],
        ["Resultado final", d(20), d(20), "Definitivo"],                               # beyond 7 days
    ]
    if not removed:
        alece.append(["Convocação para a avaliação biopsicossocial", d(4), d(4), "Convocação"])
    return json.dumps({"geradoEm": "x", "editais": [
        {"id": "Ea1135115", "b": "IDECAN", "o": "ALECE", "e": "Concurso público 2026", "g": "Títulos",
         "s": "Em andamento", "up": "Edital 06/2026", "upd": "10/12/2026", "et": alece},
        {"id": "I85e8612d", "b": "IDIB", "o": "Prefeitura de Angra dos Reis-RJ", "e": "Guarda civil municipal",
         "g": "Inscrições", "s": "Em andamento",
         "et": [["Último dia para geração do boleto e pagamento da taxa de inscrição", d(6), d(6), "Etapa"]]},
    ]}, ensure_ascii=False).encode()


def test_parse_bulletin_csv_and_json_share_stage_ids() -> None:
    csv_text = (
        "id,tipo,data,quando,edital\\_id,banca,orgao,edital,descricao,natureza\n"
        "A001,Publicada hoje,2026-12-16,Hoje,Ea1135115,IDECAN,ALECE,Concurso público 2026,Edital de convocação,Convocação\n"
        "A007,Prevista hoje,2026-12-16,Hoje,Ea1135115,IDECAN,ALECE,Concurso público 2026,"
        "Período para envio da documentação inerente à prova de títulos (16/12/2026 a 18/12/2026),Etapa\n"
    ).encode()
    stages = parse_alertas_csv(csv_text)
    assert len(stages) == 1  # "Publicada hoje" already happened
    st = stages[0]
    assert st.atividade == "Período para envio da documentação inerente à prova de títulos"
    assert (st.inicio.isoformat(), st.fim.isoformat()) == ("2026-12-16", "2026-12-18")
    same = parse_json(json.dumps({"editais": [{"id": "Ea1135115", "o": "ALECE", "et": [
        ["Período para envio da documentação inerente à prova de títulos", "2026-12-16", "2026-12-18", ""]]}]}).encode())
    assert same[0].key == st.key


@pytest.mark.asyncio
async def test_cronogramas_become_projects_and_follow_retifications(
    client: AsyncClient, db_session: AsyncSession, fake_google
) -> None:
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    fake_google.files[CRONO_ID] = {"id": CRONO_ID, "name": "cronogramas.json", "mimeType": "application/json",
                                   "modifiedTime": "2026-12-16T17:31:17Z", "webViewLink": "https://drive.google.com/x"}
    fake_google.media[CRONO_ID] = _cronograma(today)
    tokens = await _connected(client)
    res = await client.put(
        "/api/v1/capture/settings",
        json={"cronograma_file": f"https://drive.google.com/file/d/{CRONO_ID}/view?usp=drivesdk", "cronograma_enabled": True,
              "cronograma_horizon_days": 7},
        headers=_h(tokens),
    )
    assert res.status_code == 200, res.text
    assert res.json()["cronograma_file_name"] == "cronogramas.json"

    tasks = {t.title: t for t in (await db_session.execute(select(Task))).scalars()}
    assert sorted(tasks) == [
        "Convocação para a avaliação biopsicossocial",
        "Período para envio da documentação da prova de títulos",
        "Publicação do resultado preliminar da prova discursiva",
        "Último dia para geração do boleto e pagamento da taxa de inscrição",
    ]  # past stage and the one 20 days ahead are not created (7-day window, like the bulletin)
    ongoing = tasks["Período para envio da documentação da prova de títulos"]
    assert ongoing.due_has_time is False and ongoing.start_at is not None
    assert (await db_session.execute(select(TaskAssignee))).first() is None  # nobody assigned
    projects = sorted(p.name for p in (await db_session.execute(select(Project))).scalars())
    assert projects == ["IDECAN · ALECE – Concurso público 2026", "IDIB · Prefeitura de Angra dos Reis-RJ – Guarda civil municipal"]
    labels = {lbl.name for lbl in (await db_session.execute(select(TaskLabel))).scalars()}
    assert {"IDECAN", "IDIB", "Preliminar", "Convocação"} <= labels
    assert len((await db_session.execute(select(TaskLabelAssignment))).scalars().all()) >= 6

    conn = await _conn(db_session)
    # Same file version, same day: nothing is downloaded again.
    before = fake_google.downloads
    await sync.sync_connection(db_session, conn, sources={"cronograma"})
    assert fake_google.downloads == before

    # Retificação: one stage moved, one removed; the window grows to 30 days.
    fake_google.files[CRONO_ID]["modifiedTime"] = "2026-12-16T19:00:00Z"
    fake_google.media[CRONO_ID] = _cronograma(today, moved=True, removed=True)
    res = await client.put("/api/v1/capture/settings", json={"cronograma_horizon_days": 30}, headers=_h(tokens))
    assert res.status_code == 200, res.text
    moved = tasks["Publicação do resultado preliminar da prova discursiva"]
    removed = tasks["Convocação para a avaliação biopsicossocial"]
    await db_session.refresh(moved)
    await db_session.refresh(removed)
    from app.domain.deadline import TaskDeadlineService

    expected, _ = TaskDeadlineService.to_storage_utc(today + timedelta(days=5), None, "America/Sao_Paulo")
    assert moved.due_at.replace(tzinfo=UTC) == expected
    assert removed.status == "CANCELLED"
    titles = {t.title for t in (await db_session.execute(select(Task))).scalars()}
    assert "Resultado final" in titles  # entered the bigger window
    assert len((await db_session.execute(select(Project))).scalars().all()) == 2  # no duplicate projects

    status = (await client.get("/api/v1/capture", headers=_h(tokens))).json()
    assert all(ev["source"] != "CERTAME" for ev in status["recent"])


@pytest.mark.asyncio
async def test_cronograma_push_and_single_owner(client: AsyncClient, db_session: AsyncSession, fake_google, monkeypatch) -> None:
    from zoneinfo import ZoneInfo

    from app.models.user import User

    monkeypatch.setattr(get_settings(), "public_api_url", "https://api.pulse.test")
    scheduled: list = []

    async def fake_sync_by_id(conn_id, sources=None):
        scheduled.append(sources)

    monkeypatch.setattr(sync, "sync_by_id", fake_sync_by_id)
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    fake_google.files[CRONO_ID] = {"id": CRONO_ID, "name": "cronogramas.json", "mimeType": "application/json",
                                   "modifiedTime": "v1"}
    fake_google.media[CRONO_ID] = _cronograma(today)
    tokens = await _connected(client)
    res = await client.put("/api/v1/capture/settings", json={"cronograma_file": CRONO_ID, "cronograma_enabled": True},
                           headers=_h(tokens))
    assert res.status_code == 200, res.text
    watch = next(w for w in fake_google.watches if w["kind"] == "file")
    assert watch["address"] == "https://api.pulse.test/webhooks/google/cronograma"
    ok = await client.post("/webhooks/google/cronograma", headers={
        "X-Goog-Channel-ID": watch["id"], "X-Goog-Channel-Token": watch["token"], "X-Goog-Resource-State": "update"})
    assert ok.status_code == 200 and scheduled == [{"cronograma"}]

    # A colleague in the same workspace cannot turn it on too (projects would be duplicated).
    conn = await _conn(db_session)
    other = User(email="colega@pulse.dev", full_name="Bruno Colega", password_hash="x")
    db_session.add(other)
    await db_session.flush()
    from app.services.capture.service import CaptureService, CaptureSettingsIn

    svc = CaptureService(db_session, conn.organization_id, other.id, "ADMIN")
    status = await svc.status()
    assert status.cronograma_owner  # the card explains who keeps it on
    other_conn = await svc.connection(create=True)
    other_conn.google_status = "ACTIVE"
    other_conn.cronograma_file_id = CRONO_ID
    with pytest.raises(Exception, match="já são capturados"):
        await svc.update(CaptureSettingsIn(cronograma_enabled=True))


@pytest.mark.asyncio
async def test_new_schedule_creates_every_future_stage_by_default(
    client: AsyncClient, db_session: AsyncSession, fake_google, monkeypatch
) -> None:
    from zoneinfo import ZoneInfo

    from app.services.capture import cronograma

    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    fake_google.files[CRONO_ID] = {"id": CRONO_ID, "name": "cronogramas.json", "mimeType": "application/json",
                                   "modifiedTime": "v1"}
    fake_google.media[CRONO_ID] = _cronograma(today)
    tokens = await _connected(client)
    status = (await client.get("/api/v1/capture", headers=_h(tokens))).json()
    assert status["cronograma_horizon_days"] == 0  # default: as soon as the schedule is published

    monkeypatch.setattr(cronograma, "MAX_TASKS_PER_SYNC", 3)  # a big first import is split across syncs
    res = await client.put("/api/v1/capture/settings", json={"cronograma_file": CRONO_ID, "cronograma_enabled": True},
                           headers=_h(tokens))
    assert res.status_code == 200, res.text
    titles = {t.title for t in (await db_session.execute(select(Task))).scalars()}
    assert len(titles) == 3
    conn = await _conn(db_session)
    await cronograma.sync_cronograma(db_session, conn, google.GoogleApi("x"), get_settings(), budget=3)
    titles = {t.title for t in (await db_session.execute(select(Task))).scalars()}
    assert "Resultado final" in titles  # 20 days ahead: created right away
    assert "Publicação do edital de abertura" not in titles  # already over
    assert len(titles) == 5
    before = fake_google.downloads
    await cronograma.sync_cronograma(db_session, conn, google.GoogleApi("x"), get_settings())
    assert fake_google.downloads == before  # finished: nothing pending, same file version


@pytest.mark.asyncio
async def test_google_refusals_are_explained(client: AsyncClient, db_session: AsyncSession, fake_google) -> None:
    tokens = await _connected(client)
    original = fake_google.handler

    def disabled(request):
        if "/drive/v3/files/" in request.url.path:
            return httpx.Response(403, json={"error": {"code": 403, "message": "Google Drive API has not been used in project 123 before or it is disabled.",
                                                       "errors": [{"reason": "accessNotConfigured"}], "status": "PERMISSION_DENIED"}})
        return original(request)

    google.set_transport(httpx.MockTransport(disabled))
    res = await client.put("/api/v1/capture/settings", json={"cronograma_file": CRONO_ID}, headers=_h(tokens))
    assert res.json()["code"] == "GOOGLE_API_DISABLED" and "Google Drive API" in res.json()["message"]

    def scope(request):
        if "/drive/v3/files/" in request.url.path:
            return httpx.Response(403, json={"error": {"code": 403, "message": "Request had insufficient authentication scopes.",
                                                       "errors": [{"reason": "insufficientPermissions"}]}})
        return original(request)

    google.set_transport(httpx.MockTransport(scope))
    res = await client.put("/api/v1/capture/settings", json={"cronograma_file": CRONO_ID}, headers=_h(tokens))
    assert res.json()["code"] == "GOOGLE_SCOPE_MISSING"


@pytest.mark.asyncio
async def test_old_project_names_get_the_banca_unless_renamed_by_a_person(
    client: AsyncClient, db_session: AsyncSession, fake_google
) -> None:
    from zoneinfo import ZoneInfo

    from app.services.capture import cronograma

    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    fake_google.files[CRONO_ID] = {"id": CRONO_ID, "name": "cronogramas.json", "mimeType": "application/json",
                                   "modifiedTime": "v1"}
    fake_google.media[CRONO_ID] = _cronograma(today)
    tokens = await _connected(client)
    await client.put("/api/v1/capture/settings", json={"cronograma_file": CRONO_ID, "cronograma_enabled": True},
                     headers=_h(tokens))
    # Simulate projects created by the previous version (no banca), one renamed by a person since.
    events = {e.external_id: e for e in (await db_session.execute(select(CaptureEvent).where(CaptureEvent.source == "CERTAME"))).scalars()}
    alece = await db_session.get(Project, events["Ea1135115"].project_id)
    angra = await db_session.get(Project, events["I85e8612d"].project_id)
    alece.name = events["Ea1135115"].title = "ALECE – Concurso público 2026"
    angra.name, events["I85e8612d"].title = "Guarda de Angra (nosso nome)", "Prefeitura de Angra dos Reis-RJ – Guarda civil municipal"
    conn = await _conn(db_session)
    conn.cronograma_version = "r2:v1"  # stored by the previous rules
    await db_session.flush()

    await cronograma.sync_cronograma(db_session, conn, google.GoogleApi("x"), get_settings())
    await db_session.refresh(alece)
    await db_session.refresh(angra)
    assert alece.name == "IDECAN · ALECE – Concurso público 2026"
    assert angra.name == "Guarda de Angra (nosso nome)"
