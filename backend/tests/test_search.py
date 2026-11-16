"""Global search: tasks, projects, people; tenant isolation."""

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Membership
from tests.test_whatsapp import _h, _register


@pytest.mark.asyncio
async def test_search_tasks_projects_people(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "busca@pulse.dev", "Org Busca")
    h = _h(tokens)
    project = (await client.post("/api/v1/projects", json={"name": "Reforma da Loja"}, headers=h)).json()
    await client.post("/api/v1/tasks", json={"title": "Reunião com fornecedor", "project_id": project["id"], "assignee_id": tokens["user"]["id"]}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "Comprar tinta", "description": "para a reunião de sexta"}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "Outra coisa"}, headers=h)
    other = await _register(client, "carla.busca@pulse.dev", "Pessoal Carla")
    db_session.add(Membership(user_id=UUID(other["user"]["id"]), organization_id=UUID(tokens["organization"]["id"]), role="MEMBER", is_active=True, department="Reuniões"))
    await db_session.flush()

    r = await client.get("/api/v1/search?q=reuni", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    assert {t["title"] for t in data["tasks"]} == {"Reunião com fornecedor", "Comprar tinta"}
    first = next(t for t in data["tasks"] if t["title"] == "Reunião com fornecedor")
    assert first["subtitle"].startswith("Reforma da Loja")
    assert [p["title"] for p in data["people"]] == ["Ana Zap"] or any(p["subtitle"] == "Reuniões" for p in data["people"])

    proj = (await client.get("/api/v1/search?q=reforma", headers=h)).json()
    assert [p["title"] for p in proj["projects"]] == ["Reforma da Loja"]

    # Another workspace sees nothing of this one
    stranger = await _register(client, "estranho.busca@pulse.dev", "Org Estranha")
    none = (await client.get("/api/v1/search?q=reuni", headers=_h(stranger))).json()
    assert none["tasks"] == [] and none["projects"] == []

    assert (await client.get("/api/v1/search?q=a", headers=h)).status_code == 422
