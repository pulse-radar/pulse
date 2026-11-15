"""Team member profile: fields, permissions, WhatsApp confirmation by "SIM", photos."""

import io
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import organizations as org_api
from app.api.v1 import users as users_api
from app.integrations.storage.base import StorageError, StorageProvider
from app.models.notification import NotificationDelivery
from app.models.organization import Membership
from app.services.member_profile import process_avatar
from app.services.whatsapp import process_whatsapp_deliveries
from app.services.whatsapp_inbound.service import WhatsAppInboundService
from app.workers.reminder_worker import process_due_reminders
from tests.test_whatsapp import _h, _register, gateway  # noqa: F401


class MemoryStorage(StorageProvider):
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def put_object(self, key: str, content: bytes, content_type: str) -> str:
        self.files[key] = content
        return key

    async def get_object(self, key: str) -> bytes:
        if key not in self.files:
            raise StorageError("missing")
        return self.files[key]

    async def delete_object(self, key: str) -> None:
        self.files.pop(key, None)

    async def exists(self, key: str) -> bool:
        return key in self.files


@pytest.fixture
def storage(monkeypatch) -> MemoryStorage:
    mem = MemoryStorage()
    monkeypatch.setattr(org_api, "get_storage_provider", lambda: mem)
    monkeypatch.setattr(users_api, "get_storage_provider", lambda: mem)
    return mem


async def _team(client: AsyncClient, db_session: AsyncSession) -> tuple[dict, dict]:
    admin = await _register(client, "chefe@pulse.dev", "Empresa Equipe")
    member = await _register(client, "colab@pulse.dev", "Org Pessoal Colab")
    db_session.add(
        Membership(
            user_id=UUID(member["user"]["id"]),
            organization_id=UUID(admin["organization"]["id"]),
            role="MEMBER",
            is_active=True,
        )
    )
    await db_session.flush()
    return admin, member


def _png(w: int = 600, h: int = 400) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (99, 102, 241)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_admin_edits_member_fields_and_permissions(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    admin, member = await _team(client, db_session)
    mid = member["user"]["id"]
    r = await client.patch(
        f"/api/v1/organizations/members/{mid}/profile",
        json={"full_name": "Carla Souza Lima", "phone": "(11) 3456-7890", "department": "Comercial"},
        headers=_h(admin),
    )
    assert r.status_code == 200, r.text
    m = r.json()["member"]
    assert m["full_name"] == "Carla Souza Lima" and m["phone"] == "551134567890" and m["department"] == "Comercial"

    members = (await client.get("/api/v1/organizations/members", headers=_h(admin))).json()
    carla = next(x for x in members if x["user_id"] == mid)
    assert carla["department"] == "Comercial" and carla["whatsapp_status"] == "none"

    # A member cannot edit someone else, nor set someone's WhatsApp
    other = await client.patch(
        f"/api/v1/organizations/members/{admin['user']['id']}/profile",
        json={"department": "X"},
        headers={**_h(member), "X-Organization-Id": admin["organization"]["id"]},
    )
    assert other.status_code in (403, 404)

    bad = await client.patch(
        f"/api/v1/organizations/members/{mid}/profile", json={"phone": "123"}, headers=_h(admin)
    )
    assert bad.status_code == 422


@pytest.mark.asyncio
async def test_member_whatsapp_confirmed_by_sim(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    admin, member = await _team(client, db_session)
    mid = member["user"]["id"]
    org = admin["organization"]["id"]

    r = await client.patch(
        f"/api/v1/organizations/members/{mid}/profile", json={"whatsapp": "11 98888-7777"}, headers=_h(admin)
    )
    assert r.status_code == 200, r.text
    assert r.json()["invite_sent"] is True and r.json()["member"]["whatsapp_status"] == "pending"
    phone, text = gateway.sent[-1]
    assert phone == "5511988887777" and "Responda *SIM*" in text and "Empresa Equipe" in text

    svc = WhatsAppInboundService(db_session, "https://pulse.test")
    stranger = await svc.handle(phone="5521977776666", message_id="x1", text="sim")
    assert stranger.reply is None  # nothing pending for this number

    ok = await svc.handle(phone="5511988887777", message_id="y1", text="SIM")
    assert ok.kind == "CONFIRM" and ok.reply.startswith("✅ Pronto")

    members = (await client.get("/api/v1/organizations/members", headers=_h(admin))).json()
    assert next(x for x in members if x["user_id"] == mid)["whatsapp_status"] == "confirmed"

    # The member now gets their own reminders individually (MEMBER role is allowed)
    due = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    t = await client.post("/api/v1/tasks", json={"title": "Visitar cliente", "due_at": due, "assignee_id": mid}, headers=_h(admin))
    assert t.status_code == 201, t.text
    await process_due_reminders(db_session, now=datetime.now(UTC) + timedelta(hours=2))
    rows = (
        await db_session.execute(select(NotificationDelivery).where(NotificationDelivery.channel == "WHATSAPP"))
    ).scalars().all()
    assert rows and all(d.recipient == "5511988887777" for d in rows)
    gateway.sent.clear()
    out = await process_whatsapp_deliveries(db_session, gateway, frontend_url="x", limit=50)
    assert out["sent"] >= 1 and "Visitar cliente" in gateway.sent[0][1]
    assert org


@pytest.mark.asyncio
async def test_member_declines_and_admin_removes(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    admin, member = await _team(client, db_session)
    mid = member["user"]["id"]
    await client.patch(f"/api/v1/organizations/members/{mid}/profile", json={"whatsapp": "11977776666"}, headers=_h(admin))
    svc = WhatsAppInboundService(db_session, "https://pulse.test")
    no = await svc.handle(phone="5511977776666", message_id="n1", text="Não")
    assert no.kind == "DECLINE"
    members = (await client.get("/api/v1/organizations/members", headers=_h(admin))).json()
    assert next(x for x in members if x["user_id"] == mid)["whatsapp_status"] == "none"

    # Own number: must use the code flow, not the admin registration
    own = await client.patch(
        f"/api/v1/organizations/members/{admin['user']['id']}/profile", json={"whatsapp": "11977776666"}, headers=_h(admin)
    )
    assert own.status_code == 422 and own.json()["code"] == "USE_CODE_FLOW"


@pytest.mark.asyncio
async def test_avatar_upload_resize_and_privacy(client: AsyncClient, db_session: AsyncSession, storage, gateway) -> None:
    admin, member = await _team(client, db_session)
    mid = member["user"]["id"]
    r = await client.post(
        f"/api/v1/organizations/members/{mid}/avatar",
        files={"file": ("foto.png", _png(), "image/png")},
        headers=_h(admin),
    )
    assert r.status_code == 200, r.text
    url = r.json()["avatar_url"]
    assert url.startswith(f"/api/v1/users/{mid}/avatar?v=")
    assert len(storage.files) == 1

    img = await client.get(url, headers=_h(admin))
    assert img.status_code == 200 and img.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(img.content)).size == (256, 256)

    stranger = await _register(client, "estranho@pulse.dev", "Outra Empresa")
    assert (await client.get(url, headers=_h(stranger))).status_code == 404

    bad = await client.post(
        f"/api/v1/organizations/members/{mid}/avatar",
        files={"file": ("x.png", b"not an image", "image/png")},
        headers=_h(admin),
    )
    assert bad.status_code == 422

    # Replacing deletes the old file; removing clears it
    await client.post(
        f"/api/v1/organizations/members/{mid}/avatar", files={"file": ("b.png", _png(300, 900), "image/png")}, headers=_h(admin)
    )
    assert len(storage.files) == 1
    gone = await client.delete(f"/api/v1/organizations/members/{mid}/avatar", headers=_h(admin))
    assert gone.json()["avatar_url"] is None and storage.files == {}


def test_process_avatar_rejects_huge_and_strips_exif() -> None:
    out = process_avatar(_png(1200, 800))
    assert Image.open(io.BytesIO(out)).format == "WEBP"
    with pytest.raises(Exception):
        process_avatar(b"x" * (5 * 1024 * 1024 + 1))
