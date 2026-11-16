"""Manager panel: per-person workload, delays, punctuality and the load badge."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Membership
from tests.test_whatsapp import _h, _register


@pytest.mark.asyncio
async def test_workload_per_person(client: AsyncClient, db_session: AsyncSession) -> None:
    boss = await _register(client, "gestor@pulse.dev", "Empresa Painel")
    ana = await _register(client, "ana.painel@pulse.dev", "Pessoal Ana")
    org = UUID(boss["organization"]["id"])
    db_session.add(Membership(user_id=UUID(ana["user"]["id"]), organization_id=org, role="MEMBER", is_active=True, department="Comercial"))
    await db_session.flush()
    h = _h(boss)
    now = datetime.now(UTC)
    ana_id, boss_id = ana["user"]["id"], boss["user"]["id"]

    async def task(title, hours, owner, **extra):
        body = {"title": title, "assignee_id": owner, **extra}
        if hours is not None:
            body["due_at"] = (now + timedelta(hours=hours)).isoformat()
        r = await client.post("/api/v1/tasks", json=body, headers=h)
        assert r.status_code == 201, r.text
        return r.json()

    # Ana: 3 overdue -> overloaded; 1 in 3 days; 1 without date
    for i in range(3):
        await task(f"Atrasada {i}", -30 - i, ana_id)
    await task("Em 3 dias", 72, ana_id)
    await task("Sem data", None, ana_id)
    # Boss: one due in 5 days, one completed on time, one completed late
    await task("Planejar", 120, boss_id)
    on_time = await task("Entregue no prazo", 48, boss_id)
    late = await task("Entregue atrasada", -48, boss_id)
    for t in (on_time, late):
        await client.patch(f"/api/v1/tasks/{t['id']}", json={"status": "DONE", "expected_version": t["version"]}, headers=h)
    # Nobody's
    await task("Sem dono", 10, None)

    r = await client.get("/api/v1/dashboard/team", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    ana_row = next(p for p in data["people"] if p["user_id"] == ana_id)
    assert ana_row["overdue"] == 3 and ana_row["due_7d"] == 1 and ana_row["later"] == 1 and ana_row["open"] == 5
    assert ana_row["load"] == "overloaded" and ana_row["department"] == "Comercial"

    boss_row = next(p for p in data["people"] if p["user_id"] == boss_id)
    assert boss_row["open"] == 1 and boss_row["due_7d"] == 1
    assert boss_row["done_7d"] == 2 and boss_row["punctuality"] == 50 and boss_row["load"] == "ok"

    # Most delayed first; unassigned bucket at the end
    assert data["people"][0]["user_id"] == ana_id
    assert data["people"][-1]["user_id"] is None and data["people"][-1]["open"] == 1
    assert data["totals"]["open"] == 7 and data["totals"]["overdue"] == 3


@pytest.mark.asyncio
async def test_workload_admin_only_and_team_filter(client: AsyncClient, db_session: AsyncSession) -> None:
    boss = await _register(client, "chefe.painel@pulse.dev", "Empresa Filtro")
    h = _h(boss)
    team = (await client.post("/api/v1/teams", json={"name": "Vendas"}, headers=h)).json()
    await client.post("/api/v1/tasks", json={"title": "Do time", "team_id": team["id"]}, headers=h)
    r = await client.get(f"/api/v1/dashboard/team?team_id={team['id']}", headers=h)
    assert r.status_code == 200
    assert r.json()["people"] == [] or all(p["user_id"] is None for p in r.json()["people"])
    assert r.json()["totals"]["open"] == 1

    await db_session.execute(
        update(Membership).where(Membership.user_id == UUID(boss["user"]["id"])).values(role="MEMBER")
    )
    await db_session.flush()
    assert (await client.get("/api/v1/dashboard/team", headers=h)).status_code == 403
