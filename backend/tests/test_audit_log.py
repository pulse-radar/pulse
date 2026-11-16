"""Audit trail screen: filters, names, CSV export, admin only, isolated per workspace."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Membership
from tests.test_whatsapp import _h, _register


@pytest.mark.asyncio
async def test_audit_trail_for_admins(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "auditoria@pulse.dev", "Org Auditoria")
    h = _h(tokens)
    project = (await client.post("/api/v1/projects", json={"name": "Obra Centro"}, headers=h)).json()
    task = (await client.post("/api/v1/tasks", json={"title": "Comprar cimento", "project_id": project["id"]}, headers=h)).json()
    gone = (await client.post("/api/v1/tasks", json={"title": "Tarefa apagada"}, headers=h)).json()
    await client.delete(f"/api/v1/tasks/{gone['id']}", headers=h)

    page = (await client.get("/api/v1/audit", headers=h)).json()
    assert page["total"] >= 4
    first = page["items"][0]
    assert first["action"] == "TASK_DELETED" and first["entity_label"] == "Tarefa apagada"  # newest first, deleted title kept
    assert first["actor_name"] == tokens["user"]["full_name"]
    created = next(i for i in page["items"] if i["action"] == "TASK_CREATED" and i["entity_id"] == task["id"])
    assert created["entity_label"] == "Comprar cimento"

    projects = (await client.get("/api/v1/audit?category=projects", headers=h)).json()
    assert {i["action"] for i in projects["items"]} == {"PROJECT_CREATED"}
    assert projects["items"][0]["entity_label"] == "Obra Centro"
    one = (await client.get(f"/api/v1/audit?entity_id={task['id']}", headers=h)).json()
    assert one["total"] == 1
    paged = (await client.get("/api/v1/audit?limit=1&offset=1", headers=h)).json()
    assert len(paged["items"]) == 1 and paged["items"][0]["id"] == page["items"][1]["id"]
    assert (await client.get("/api/v1/audit?since=2000-01-01&until=2000-01-02", headers=h)).json()["total"] == 0

    csv = await client.get("/api/v1/audit/export.csv?category=tasks", headers=h)
    assert csv.status_code == 200 and "attachment" in csv.headers["content-disposition"]
    text = csv.content.decode("utf-8-sig")
    assert text.splitlines()[0] == "Data;Quem;Ação;Tipo;Item" and "Comprar cimento" in text and "Obra Centro" not in text

    # Other workspace sees nothing of this one
    other = await _register(client, "outra.auditoria@pulse.dev", "Outra Auditoria")
    theirs = (await client.get("/api/v1/audit", headers=_h(other))).json()
    assert all(i["entity_label"] not in {"Comprar cimento", "Obra Centro"} for i in theirs["items"])

    # Members cannot see the audit trail
    m = await db_session.get(Membership, (await _membership_id(db_session, tokens)))
    m.role = "MEMBER"
    await db_session.commit()
    assert (await client.get("/api/v1/audit", headers=h)).status_code == 403


async def _membership_id(session: AsyncSession, tokens: dict):
    from uuid import UUID

    from sqlalchemy import select

    return await session.scalar(
        select(Membership.id).where(Membership.user_id == UUID(tokens["user"]["id"]))
    )
