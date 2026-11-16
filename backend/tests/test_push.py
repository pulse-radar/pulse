"""Web Push: keys, device subscription, notifications delivered to devices, dead devices dropped."""

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import NotificationDelivery
from app.models.push import PushSubscription
from app.services import push
from tests.test_whatsapp import _h, _register

SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc123", "p256dh": "BOrandomkeyrandomkey123", "auth": "authsecret12"}


@pytest.mark.asyncio
async def test_push_end_to_end(client: AsyncClient, db_session: AsyncSession, monkeypatch) -> None:
    sent: list[tuple[str, dict]] = []
    status = {"code": 201}

    def fake(sub, data, private_pem, subject):
        assert "BEGIN PRIVATE KEY" in private_pem and subject.startswith("mailto:")
        sent.append((sub.endpoint, data))
        return status["code"]

    monkeypatch.setattr(push, "SENDER", fake)
    owner = await _register(client, "push@pulse.dev", "Org Push")
    h = _h(owner)

    first = (await client.get("/api/v1/push", headers=h)).json()
    assert first["devices"] == 0 and len(first["public_key"]) > 80
    assert (await client.get("/api/v1/push", headers=h)).json()["public_key"] == first["public_key"]  # stable

    assert (await client.post("/api/v1/push/subscriptions", json=SUB, headers=h)).status_code == 204
    await client.post("/api/v1/push/subscriptions", json=SUB, headers=h)  # same device twice
    assert (await client.get("/api/v1/push", headers=h)).json()["devices"] == 1

    test = (await client.post("/api/v1/push/test", headers=h)).json()
    assert test["devices"] == 1 and sent[-1][1]["title"] == "PULSE ✅"

    # A notification (task assigned by someone else) becomes a push to the device
    other = await _register(client, "push.outro@pulse.dev", "Org Push 2")
    member_inv = (await client.post("/api/v1/invitations", json={"email": "push.membro@pulse.dev", "role": "ADMIN"}, headers=h)).json()
    member = (await client.post("/api/v1/invitations/accept", json={"token": member_inv["invite_token"], "full_name": "Carla Admin", "password": "StrongPassword123!"})).json()
    client.cookies.clear()
    task = (await client.post("/api/v1/tasks", json={"title": "Ligar para o cliente", "assignee_id": owner["user"]["id"]}, headers=_h(member))).json()
    queued = await db_session.scalar(select(func.count(NotificationDelivery.id)).where(NotificationDelivery.channel == "PUSH"))
    assert queued == 1
    stats = await push.process_push_deliveries(db_session)
    assert stats == {"sent": 1, "failed": 0}
    title, payload = sent[-1][0], sent[-1][1]
    assert payload["url"] == f"/tasks?task={task['id']}" and "Ligar para o cliente" in payload["body"]

    # Device gone (410) -> removed
    status["code"] = 410
    await client.post("/api/v1/push/test", headers=h)
    assert await db_session.scalar(select(func.count(PushSubscription.id))) == 0
    assert other  # second workspace exists just to make sure nothing leaks
    # People without devices get no PUSH deliveries
    await client.post("/api/v1/tasks", json={"title": "Outra", "assignee_id": owner["user"]["id"]}, headers=_h(member))
    assert await db_session.scalar(select(func.count(NotificationDelivery.id)).where(NotificationDelivery.channel == "PUSH")) == 1

    # Unsubscribe only removes your own device
    await client.post("/api/v1/push/subscriptions", json=SUB, headers=h)
    await client.post("/api/v1/push/subscriptions/remove", json={"endpoint": SUB["endpoint"]}, headers=_h(other))
    assert await db_session.scalar(select(func.count(PushSubscription.id))) == 1
    await client.post("/api/v1/push/subscriptions/remove", json={"endpoint": SUB["endpoint"]}, headers=h)
    assert await db_session.scalar(select(func.count(PushSubscription.id))) == 0
    assert UUID(owner["user"]["id"])
