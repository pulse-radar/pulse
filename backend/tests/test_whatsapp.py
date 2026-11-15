"""WhatsApp: number verification, opt-in, delivery queue and platform-admin pairing."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import whatsapp as whatsapp_api
from app.core.config import Settings, get_settings
from app.integrations.whatsapp.base import (
    WhatsAppDeliveryResult,
    WhatsAppGateway,
    WhatsAppGatewayStatus,
    WhatsAppGroup,
    WhatsAppGroupError,
)
from app.integrations.whatsapp.registry import reset_whatsapp_gateway, set_whatsapp_gateway
from app.models.notification import NotificationDelivery
from app.services.whatsapp import mask_phone, normalize_phone, process_whatsapp_deliveries
from app.workers.reminder_worker import process_due_reminders

PASSWORD = "StrongPassword123!"


class FakeGateway(WhatsAppGateway):
    name = "fake"

    def __init__(self) -> None:
        self.state = "connected"
        self.sent: list[tuple[str, str]] = []
        self.fail_with: WhatsAppDeliveryResult | None = None
        self.paired = False
        self.joined: list[str] = []
        self.left: list[str] = []

    def status(self) -> WhatsAppGatewayStatus:
        qr = "2@fake-qr" if self.state == "pairing" else None
        return WhatsAppGatewayStatus(provider=self.name, state=self.state, qr=qr, phone="5511900001111")

    async def send_text(self, phone: str, text: str) -> WhatsAppDeliveryResult:
        if self.fail_with is not None:
            return self.fail_with
        self.sent.append((phone, text))
        return WhatsAppDeliveryResult(True, self.name, external_message_id=f"m{len(self.sent)}")

    async def pair(self) -> None:
        self.paired = True
        self.state = "pairing"

    async def logout(self) -> None:
        self.state = "idle"

    async def join_group(self, invite: str) -> WhatsAppGroup:
        if "revogado" in invite:
            raise WhatsAppGroupError("Link de convite inválido ou revogado.")
        self.joined.append(invite)
        return WhatsAppGroup(jid="120363000000000001@g.us", name="Equipe Comercial")

    async def leave_group(self, jid: str) -> None:
        self.left.append(jid)


@pytest.fixture
def gateway():
    fake = FakeGateway()
    set_whatsapp_gateway(fake)
    yield fake
    reset_whatsapp_gateway()


async def _register(client: AsyncClient, email: str, org: str = "WA Org") -> dict:
    res = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ana Zap", "email": email, "password": PASSWORD, "organization_name": org},
    )
    assert res.status_code == 201, res.text
    client.cookies.clear()
    return res.json()


def _h(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _last_code(gateway: FakeGateway) -> str:
    text = gateway.sent[-1][1]
    return text.split("*")[3]


def test_normalize_phone_defaults_to_brazil_and_rejects_garbage() -> None:
    assert normalize_phone("(11) 98765-4321") == "5511987654321"
    assert normalize_phone("+55 11 98765-4321") == "5511987654321"
    assert normalize_phone("+351 912 345 678") == "351912345678"
    assert mask_phone("5511987654321") == "+55 •••• 4321"
    with pytest.raises(Exception):
        normalize_phone("123")


@pytest.mark.asyncio
async def test_verification_flow_enables_channel(client: AsyncClient, gateway: FakeGateway) -> None:
    tokens = await _register(client, "zap@pulse.dev")
    me = (await client.get("/api/v1/whatsapp/me", headers=_h(tokens))).json()
    assert me == {
        "enabled": True,
        "available": True,
        "phone": None,
        "verified": False,
        "is_platform_admin": False,
        "individual_allowed": True,
    }

    # Cannot opt in before confirming a number
    denied = await client.put("/api/v1/notifications/preferences", json={"whatsapp_enabled": True}, headers=_h(tokens))
    assert denied.status_code == 400 and denied.json()["code"] == "WHATSAPP_NOT_VERIFIED"

    sent = await client.post("/api/v1/whatsapp/me/phone", json={"phone": "(11) 98765-4321"}, headers=_h(tokens))
    assert sent.status_code == 200, sent.text
    assert sent.json()["phone"] == "+55 •••• 4321"
    assert gateway.sent[-1][0] == "5511987654321"
    code = _last_code(gateway)
    assert len(code) == 6 and code.isdigit()

    wrong = "000000" if code != "000000" else "111111"
    bad = await client.post("/api/v1/whatsapp/me/verify", json={"code": wrong}, headers=_h(tokens))
    assert bad.status_code == 400 and bad.json()["code"] == "WHATSAPP_CODE_INVALID"

    ok = await client.post("/api/v1/whatsapp/me/verify", json={"code": code}, headers=_h(tokens))
    assert ok.status_code == 200, ok.text
    assert ok.json()["verified"] is True and ok.json()["phone"] == "+55 •••• 4321"

    # Code is single-use
    again = await client.post("/api/v1/whatsapp/me/verify", json={"code": code}, headers=_h(tokens))
    assert again.status_code == 400

    prefs = (await client.get("/api/v1/notifications/preferences", headers=_h(tokens))).json()
    assert prefs["whatsapp_enabled"] is True

    removed = await client.delete("/api/v1/whatsapp/me/phone", headers=_h(tokens))
    assert removed.json()["verified"] is False
    prefs = (await client.get("/api/v1/notifications/preferences", headers=_h(tokens))).json()
    assert prefs["whatsapp_enabled"] is False


@pytest.mark.asyncio
async def test_code_attempts_rate_limit_and_unavailable(client: AsyncClient, gateway: FakeGateway) -> None:
    tokens = await _register(client, "limite@pulse.dev")
    for _ in range(3):
        r = await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(tokens))
        assert r.status_code == 200
    r = await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(tokens))
    assert r.status_code == 429

    # Brute force: after 5 wrong attempts even the right code is refused
    code = _last_code(gateway)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        await client.post("/api/v1/whatsapp/me/verify", json={"code": wrong}, headers=_h(tokens))
    blocked = await client.post("/api/v1/whatsapp/me/verify", json={"code": code}, headers=_h(tokens))
    assert blocked.status_code == 400

    other = await _register(client, "semzap@pulse.dev", "Outra")
    gateway.fail_with = WhatsAppDeliveryResult(False, "fake", error="no", retryable=False)
    r = await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11912345678"}, headers=_h(other))
    assert r.status_code == 422 and r.json()["code"] == "PHONE_NOT_ON_WHATSAPP"

    gateway.fail_with = None
    gateway.state = "idle"
    r = await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11912345678"}, headers=_h(other))
    assert r.status_code == 503


@pytest.mark.asyncio
async def test_reminders_are_queued_and_sent_over_whatsapp(
    client: AsyncClient, db_session: AsyncSession, gateway: FakeGateway
) -> None:
    tokens = await _register(client, "lembrete@pulse.dev")
    user_id = tokens["user"]["id"]
    await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(tokens))
    await client.post("/api/v1/whatsapp/me/verify", json={"code": _last_code(gateway)}, headers=_h(tokens))
    gateway.sent.clear()

    due = (datetime.now(UTC) + timedelta(days=4)).isoformat()
    task = (
        await client.post(
            "/api/v1/tasks", json={"title": "Relatório mensal", "due_at": due, "assignee_id": user_id}, headers=_h(tokens)
        )
    ).json()
    assert task["id"]

    stats = await process_due_reminders(db_session, now=datetime.now(UTC) + timedelta(days=2))
    assert stats["sent"] >= 1
    queued = (
        await db_session.execute(select(NotificationDelivery).where(NotificationDelivery.channel == "WHATSAPP"))
    ).scalars().all()
    assert queued and all(d.status == "PENDING" and d.recipient == "5511987654321" for d in queued)

    # Disconnected: nothing is sent and the queue is kept
    gateway.state = "connecting"
    out = await process_whatsapp_deliveries(db_session, gateway, frontend_url="https://pulse.test")
    assert out["sent"] == 0 and not gateway.sent

    gateway.state = "connected"
    out = await process_whatsapp_deliveries(db_session, gateway, frontend_url="https://pulse.test", limit=50)
    assert out["sent"] == len(queued)
    phone, text = gateway.sent[0]
    assert phone == "5511987654321"
    assert "Relatório mensal" in text and "https://pulse.test/tasks" in text

    # Idempotent: nothing left to send
    again = await process_whatsapp_deliveries(db_session, gateway, frontend_url="https://pulse.test", limit=50)
    assert again["sent"] == 0


@pytest.mark.asyncio
async def test_retryable_failures_then_give_up(db_session: AsyncSession, client: AsyncClient, gateway) -> None:
    tokens = await _register(client, "falha@pulse.dev")
    await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(tokens))
    await client.post("/api/v1/whatsapp/me/verify", json={"code": _last_code(gateway)}, headers=_h(tokens))
    due = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    await client.post(
        "/api/v1/tasks", json={"title": "Hoje", "due_at": due, "assignee_id": tokens["user"]["id"]}, headers=_h(tokens)
    )
    await process_due_reminders(db_session, now=datetime.now(UTC) + timedelta(hours=2))

    gateway.fail_with = WhatsAppDeliveryResult(False, "fake", error="timeout")
    for _ in range(5):
        await process_whatsapp_deliveries(db_session, gateway, frontend_url="x", limit=50)
    rows = (
        await db_session.execute(select(NotificationDelivery).where(NotificationDelivery.channel == "WHATSAPP"))
    ).scalars().all()
    assert rows and all(r.status == "FAILED" and r.attempts == 5 for r in rows)


@pytest.mark.asyncio
async def test_unverified_users_never_get_whatsapp(db_session: AsyncSession, client: AsyncClient, gateway) -> None:
    tokens = await _register(client, "semnumero@pulse.dev")
    due = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    await client.post(
        "/api/v1/tasks", json={"title": "X", "due_at": due, "assignee_id": tokens["user"]["id"]}, headers=_h(tokens)
    )
    await process_due_reminders(db_session, now=datetime.now(UTC) + timedelta(hours=2))
    rows = (
        await db_session.execute(select(NotificationDelivery).where(NotificationDelivery.channel == "WHATSAPP"))
    ).scalars().all()
    assert rows == []


@pytest.mark.asyncio
async def test_admin_pairing_is_platform_admin_only(client: AsyncClient, gateway: FakeGateway, monkeypatch) -> None:
    admin = await _register(client, "dono@pulse.dev", "Plataforma")
    other = await _register(client, "membro@pulse.dev", "Cliente")
    settings = Settings(platform_admin_emails="Dono@Pulse.dev, outro@x.com")
    monkeypatch.setattr(whatsapp_api, "get_settings", lambda: settings)

    assert (await client.get("/api/v1/whatsapp/admin/status", headers=_h(other))).status_code == 403
    assert (await client.post("/api/v1/whatsapp/admin/connect", headers=_h(other))).status_code == 403
    assert (await client.get("/api/v1/whatsapp/me", headers=_h(other))).json()["is_platform_admin"] is False

    gateway.state = "idle"
    res = await client.post("/api/v1/whatsapp/admin/connect", headers=_h(admin))
    assert res.status_code == 200 and gateway.paired
    body = res.json()
    assert body["state"] == "pairing" and body["qr_svg"].startswith("data:image/svg+xml")
    assert body["phone"] == "+55 •••• 1111"

    gateway.state = "connected"
    test = await client.post("/api/v1/whatsapp/admin/test", json={"phone": "11987654321"}, headers=_h(admin))
    assert test.status_code == 200 and gateway.sent[-1][0] == "5511987654321"

    out = await client.post("/api/v1/whatsapp/admin/logout", headers=_h(admin))
    assert out.json()["state"] == "idle"


@pytest.mark.asyncio
async def test_disabled_provider(client: AsyncClient) -> None:
    set_whatsapp_gateway(None)
    try:
        tokens = await _register(client, "off@pulse.dev")
        me = (await client.get("/api/v1/whatsapp/me", headers=_h(tokens))).json()
        assert me["enabled"] is False and me["available"] is False
        r = await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(tokens))
        assert r.status_code == 503
    finally:
        reset_whatsapp_gateway()


def test_session_dsn_is_pinned_to_private_schema() -> None:
    s = Settings(database_url="postgresql://u:p@db.example.com:5432/postgres", db_ssl=True)
    dsn = s.whatsapp_session_dsn()
    assert dsn.startswith("postgres://u:p@db.example.com:5432/postgres?")
    assert "sslmode=require" in dsn and "search_path=whatsapp_session" in dsn
    assert get_settings().whatsapp_provider in {"none", "embedded", "evolution"}
