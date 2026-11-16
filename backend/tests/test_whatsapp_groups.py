"""WhatsApp groups (team/project daily digest) and admin-only individual reminders."""

from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Membership
from app.models.whatsapp import WhatsAppGroupLink
from app.services.whatsapp import enqueue_whatsapp_delivery
from app.services.whatsapp_groups import digest_due, process_group_digests
from tests.test_whatsapp import FakeGateway, _h, _last_code, _register, gateway  # noqa: F401

SP = ZoneInfo("America/Sao_Paulo")


def _at(day: datetime, hour: int, minute: int = 0) -> datetime:
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0).astimezone(UTC)


def _next_weekday(start: datetime, weekday: int) -> datetime:
    return start + timedelta(days=(weekday - start.weekday()) % 7)


async def _team_with_task(client: AsyncClient, tokens: dict) -> tuple[str, str]:
    h = _h(tokens)
    team = (await client.post("/api/v1/teams", json={"name": "Comercial"}, headers=h)).json()
    add = await client.post(
        f"/api/v1/teams/{team['id']}/members", json={"user_id": tokens["user"]["id"]}, headers=h
    )
    assert add.status_code in (200, 201, 409), add.text
    return team["id"], tokens["user"]["id"]


@pytest.mark.asyncio
async def test_link_team_group_and_daily_digest(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    tokens = await _register(client, "grupo@pulse.dev", "Org Grupo")
    h = _h(tokens)
    team_id, user_id = await _team_with_task(client, tokens)

    now = datetime.now(SP)
    for title, delta in (
        ("Proposta atrasada", -2),
        ("Entrega de hoje", 0),
        ("Visita amanhã", 1),
        ("Planejamento", 2),
        ("Inventário", 5),
        ("Treinamento", 7),
        ("Longe", 20),
    ):
        due = (now + timedelta(days=delta)).replace(hour=23, minute=30)
        if delta < 0:
            due = (now + timedelta(days=delta)).replace(hour=10)
        r = await client.post(
            "/api/v1/tasks", json={"title": title, "due_at": due.isoformat(), "assignee_id": user_id}, headers=h
        )
        assert r.status_code == 201, r.text

    bad = await client.post(
        "/api/v1/whatsapp/groups",
        json={"target_type": "TEAM", "target_id": team_id, "invite_link": "https://chat.whatsapp.com/revogado123"},
        headers=h,
    )
    assert bad.status_code == 422 and "revogado" in bad.json()["message"]

    created = await client.post(
        "/api/v1/whatsapp/groups",
        json={
            "target_type": "TEAM",
            "target_id": team_id,
            "invite_link": "https://chat.whatsapp.com/AbCdEfGhIj12345",
            "digest_hour": 8,
            "digest_minute": 30,
        },
        headers=h,
    )
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["target_name"] == "Comercial" and link["group_name"] == "Equipe Comercial"
    assert gateway.joined == ["https://chat.whatsapp.com/AbCdEfGhIj12345"]

    dup = await client.post(
        "/api/v1/whatsapp/groups",
        json={"target_type": "TEAM", "target_id": team_id, "invite_link": "https://chat.whatsapp.com/Outro1234567"},
        headers=h,
    )
    assert dup.status_code == 409

    listed = (await client.get("/api/v1/whatsapp/groups", headers=h)).json()
    assert [g["id"] for g in listed] == [link["id"]]

    # Send now (manual test) shows the three sections and skips far-away tasks
    gateway.sent.clear()
    sent = await client.post(f"/api/v1/whatsapp/groups/{link['id']}/send-now", headers=h)
    assert sent.status_code == 200, sent.text
    jid, text = gateway.sent[-1]
    assert jid == "120363000000000001@g.us"
    assert "*PULSE — Time Comercial*" in text
    assert "🔴 *Atrasadas (1)*" in text and "Proposta atrasada — Ana" in text
    assert "Entrega de hoje" in text and "Longe" not in text
    assert "🟡 *Amanhã (1)*\n• Visita amanhã" in text
    assert "🔵 *Em até 3 dias (1)*\n• Planejamento" in text
    assert "🟣 *Em até 5 dias (1)*\n• Inventário" in text
    assert "⚪ *Em até 7 dias (1)*\n• Treinamento" in text

    # Scheduled digest: once per day, only after 08:30, weekdays only
    row = await db_session.get(WhatsAppGroupLink, UUID(link["id"]))
    monday = _next_weekday(datetime.now(SP), 0)
    gateway.sent.clear()
    assert (await process_group_digests(db_session, gateway, frontend_url="x", now=_at(monday, 8, 0)))["sent"] == 0
    assert (await process_group_digests(db_session, gateway, frontend_url="x", now=_at(monday, 8, 31)))["sent"] == 1
    assert (await process_group_digests(db_session, gateway, frontend_url="x", now=_at(monday, 15, 0)))["sent"] == 0
    saturday = _next_weekday(datetime.now(SP), 5)
    assert not digest_due(row, _at(saturday, 10))

    # Disconnected: nothing goes out
    gateway.state = "connecting"
    tuesday = monday + timedelta(days=1)
    assert (await process_group_digests(db_session, gateway, frontend_url="x", now=_at(tuesday, 9)))["sent"] == 0
    gateway.state = "connected"

    # Pause, then unlink (the PULSE number leaves the group)
    paused = await client.patch(f"/api/v1/whatsapp/groups/{link['id']}", json={"enabled": False}, headers=h)
    assert paused.json()["enabled"] is False
    assert (await process_group_digests(db_session, gateway, frontend_url="x", now=_at(tuesday, 9)))["sent"] == 0
    gone = await client.delete(f"/api/v1/whatsapp/groups/{link['id']}", headers=h)
    assert gone.status_code == 204 and gateway.left == ["120363000000000001@g.us"]


@pytest.mark.asyncio
async def test_project_group_and_tenant_isolation(client: AsyncClient, gateway) -> None:
    a = await _register(client, "proj@pulse.dev", "Org A")
    b = await _register(client, "intruso@pulse.dev", "Org B")
    project = (await client.post("/api/v1/projects", json={"name": "Site novo"}, headers=_h(a))).json()
    due = (datetime.now(UTC) + timedelta(hours=30)).isoformat()
    await client.post(
        "/api/v1/tasks",
        json={"title": "Homologar layout", "due_at": due, "project_id": project["id"], "assignee_id": a["user"]["id"]},
        headers=_h(a),
    )

    # Another workspace cannot link someone else's project
    other = await client.post(
        "/api/v1/whatsapp/groups",
        json={"target_type": "PROJECT", "target_id": project["id"], "invite_link": "chat.whatsapp.com/AbCdEfGhIj99"},
        headers=_h(b),
    )
    assert other.status_code == 404

    link = (
        await client.post(
            "/api/v1/whatsapp/groups",
            json={"target_type": "PROJECT", "target_id": project["id"], "invite_link": "chat.whatsapp.com/AbCdEfGhIj99"},
            headers=_h(a),
        )
    ).json()
    assert link["target_name"] == "Site novo"
    assert (await client.get("/api/v1/whatsapp/groups", headers=_h(b))).json() == []
    assert (await client.post(f"/api/v1/whatsapp/groups/{link['id']}/send-now", headers=_h(b))).status_code == 404

    await client.post(f"/api/v1/whatsapp/groups/{link['id']}/send-now", headers=_h(a))
    text = gateway.sent[-1][1]
    assert "Projeto Site novo" in text and "Homologar layout" in text and f"/projects/{project['id']}" in text


@pytest.mark.asyncio
async def test_individual_whatsapp_not_for_viewers(
    client: AsyncClient, db_session: AsyncSession, gateway: FakeGateway
) -> None:
    owner = await _register(client, "dona@pulse.dev", "Org Dona")
    member = await _register(client, "membro2@pulse.dev", "Org do Membro")
    # The member confirms a number while admin of their own workspace...
    await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(member))
    await client.post("/api/v1/whatsapp/me/verify", json={"code": _last_code(gateway)}, headers=_h(member))

    # ...and is a read-only VIEWER in the owner's workspace.
    owner_org = UUID(owner["organization"]["id"])
    member_id = UUID(member["user"]["id"])
    db_session.add(Membership(user_id=member_id, organization_id=owner_org, role="VIEWER", is_active=True))
    await db_session.flush()

    queued = await enqueue_whatsapp_delivery(
        db_session,
        organization_id=owner_org,
        user_id=member_id,
        notification_id=UUID(int=1),
        notification_type="REMINDER_TODAY",
        idempotency_key="k-member",
    )
    assert queued is False

    own_org = UUID(member["organization"]["id"])
    assert await enqueue_whatsapp_delivery(
        db_session,
        organization_id=own_org,
        user_id=member_id,
        notification_id=UUID(int=2),
        notification_type="REMINDER_TODAY",
        idempotency_key="k-admin",
    )
    rows = (await db_session.execute(select(Membership).where(Membership.user_id == member_id))).scalars().all()
    assert {r.role for r in rows} == {"OWNER", "VIEWER"}


@pytest.mark.asyncio
async def test_general_managers_group_covers_whole_workspace(client: AsyncClient, gateway) -> None:
    tokens = await _register(client, "gestores@pulse.dev", "Empresa Gestores")
    h = _h(tokens)
    uid = tokens["user"]["id"]
    team = (await client.post("/api/v1/teams", json={"name": "Operações"}, headers=h)).json()
    project = (await client.post("/api/v1/projects", json={"name": "Expansão"}, headers=h)).json()
    soon = (datetime.now(UTC) + timedelta(hours=30)).isoformat()
    for body in (
        {"title": "Inventário", "team_id": team["id"]},
        {"title": "Contrato do galpão", "project_id": project["id"]},
        {"title": "Tarefa solta"},
    ):
        r = await client.post("/api/v1/tasks", json={**body, "due_at": soon, "assignee_id": uid}, headers=h)
        assert r.status_code == 201, r.text

    created = await client.post(
        "/api/v1/whatsapp/groups",
        json={"target_type": "ORGANIZATION", "invite_link": "https://chat.whatsapp.com/KLA8BqDR6Em21KgHgwJw9x?s=cl&p=a"},
        headers=h,
    )
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["target_type"] == "ORGANIZATION"
    assert link["target_id"] == tokens["organization"]["id"]
    assert link["target_name"] == "Empresa Gestores"

    again = await client.post(
        "/api/v1/whatsapp/groups",
        json={"target_type": "ORGANIZATION", "invite_link": "https://chat.whatsapp.com/OutroGrupo1234"},
        headers=h,
    )
    assert again.status_code == 409 and again.json()["message"] == "Já existe um grupo geral."

    await client.post(f"/api/v1/whatsapp/groups/{link['id']}/send-now", headers=h)
    text = gateway.sent[-1][1]
    assert "*PULSE — Visão geral · Empresa Gestores*" in text
    assert "Inventário — Ana" in text and "_Operações_" in text
    assert "Contrato do galpão" in text and "_Expansão_" in text
    assert "Tarefa solta" in text

    # A team/project link still requires choosing which one
    missing = await client.post(
        "/api/v1/whatsapp/groups",
        json={"target_type": "TEAM", "invite_link": "https://chat.whatsapp.com/AbCdEfGhIj12345"},
        headers=h,
    )
    assert missing.status_code == 422
