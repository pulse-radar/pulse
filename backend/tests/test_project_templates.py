"""Project templates: built-ins, create a project from one, save a project as one."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task, TaskChecklist
from tests.test_whatsapp import _h, _register

SP = ZoneInfo("America/Sao_Paulo")


def _local(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(SP)


@pytest.mark.asyncio
async def test_create_project_from_builtin_template(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "modelo@pulse.dev", "Org Modelos")
    h = _h(tokens)
    templates = (await client.get("/api/v1/project-templates", headers=h)).json()
    keys = {t["id"] for t in templates}
    assert {"builtin:abertura-loja", "builtin:onboarding", "builtin:evento", "builtin:campanha", "builtin:fechamento-mensal"} <= keys
    loja = next(t for t in templates if t["id"] == "builtin:abertura-loja")
    assert loja["builtin"] and loja["duration_days"] == 21 and len(loja["items"]) == 6

    start = date.today() + timedelta(days=3)
    r = await client.post(
        "/api/v1/project-templates/instantiate",
        json={"template_id": "builtin:abertura-loja", "name": "Loja Shopping Norte", "start_date": start.isoformat(), "assignee_id": tokens["user"]["id"]},
        headers=h,
    )
    assert r.status_code == 201, r.text
    project_id = r.json()["project_id"]

    tasks = (await client.get(f"/api/v1/tasks?project_id={project_id}&limit=50", headers=h)).json()["items"]
    assert len(tasks) == 6
    by_title = {t["title"]: t for t in tasks}
    assert _local(by_title["Assinar contrato de locação"]["due_at"]).date() == start
    assert _local(by_title["Inauguração"]["due_at"]).date() == start + timedelta(days=21)
    assert by_title["Inauguração"]["priority"] == "URGENT" and by_title["Inauguração"]["due_has_time"] is False
    assert all(t["assignee"]["id"] == tokens["user"]["id"] for t in tasks)
    n_check = await db_session.scalar(select(func.count(TaskChecklist.id)))
    assert n_check == 18  # 6 tasks x 3 checklist items

    project = (await client.get(f"/api/v1/projects/{project_id}", headers=h)).json()
    assert project["name"] == "Loja Shopping Norte"


@pytest.mark.asyncio
async def test_save_project_as_template_and_reuse(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "salvar@pulse.dev", "Org Salvar")
    h = _h(tokens)
    project = (await client.post("/api/v1/projects", json={"name": "Auditoria interna"}, headers=h)).json()
    base = datetime(2026, 12, 1, 12, 0, tzinfo=SP)
    for title, offset in (("Levantar documentos", 0), ("Entrevistas", 4), ("Relatório final", 10)):
        await client.post(
            "/api/v1/tasks",
            json={"title": title, "project_id": project["id"], "due_at": (base + timedelta(days=offset)).isoformat(), "recurrence": "MONTHLY:1" if offset == 0 else None},
            headers=h,
        )
    first = (await client.get(f"/api/v1/tasks?project_id={project['id']}", headers=h)).json()["items"]
    entrevistas = next(t for t in first if t["title"] == "Entrevistas")
    await client.post(f"/api/v1/tasks/{entrevistas['id']}/checklist", json={"title": "Financeiro"}, headers=h)

    saved = await client.post("/api/v1/project-templates", json={"project_id": project["id"], "name": "Auditoria"}, headers=h)
    assert saved.status_code == 201, saved.text
    tpl = saved.json()
    assert tpl["builtin"] is False and tpl["duration_days"] == 10
    items = {i["title"]: i for i in tpl["items"]}
    assert items["Entrevistas"]["offset_days"] == 4 and items["Entrevistas"]["checklist"] == ["Financeiro"]
    assert items["Levantar documentos"]["recurrence"] == "MONTHLY:1"

    listed = (await client.get("/api/v1/project-templates", headers=h)).json()
    assert listed[0]["id"] == tpl["id"]  # own templates first

    r = await client.post(
        "/api/v1/project-templates/instantiate",
        json={"template_id": tpl["id"], "name": "Auditoria 2027", "start_date": "2027-03-01"},
        headers=h,
    )
    new_tasks = (await client.get(f"/api/v1/tasks?project_id={r.json()['project_id']}", headers=h)).json()["items"]
    assert sorted(_local(t["due_at"]).date().isoformat() for t in new_tasks) == ["2027-03-01", "2027-03-05", "2027-03-11"]

    other = await _register(client, "outro.modelo@pulse.dev", "Outra Org")
    assert (await client.post(
        "/api/v1/project-templates/instantiate",
        json={"template_id": tpl["id"], "name": "Invasão", "start_date": "2027-03-01"},
        headers=_h(other),
    )).status_code == 404

    assert (await client.delete("/api/v1/project-templates/builtin:evento", headers=h)).status_code == 422
    assert (await client.delete(f"/api/v1/project-templates/{tpl['id']}", headers=h)).status_code == 204
    assert await db_session.scalar(select(func.count(Task.id)).where(Task.title == "Relatório final")) == 2
