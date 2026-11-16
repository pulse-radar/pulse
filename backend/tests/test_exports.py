"""Excel export: filters, readable columns, formula injection neutralized, isolation."""

import io
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_whatsapp import _h, _register


@pytest.mark.asyncio
async def test_tasks_to_excel(client: AsyncClient, db_session: AsyncSession) -> None:
    me = await _register(client, "excel@pulse.dev", "Org Excel")
    h = _h(me)
    project = (await client.post("/api/v1/projects", json={"name": "Loja Centro"}, headers=h)).json()
    late = datetime.now(UTC) - timedelta(days=2)
    await client.post("/api/v1/tasks", json={"title": "Pagar fornecedor", "priority": "HIGH", "due_at": late.isoformat(), "project_id": project["id"], "assignee_id": me["user"]["id"]}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "=HYPERLINK(\"http://mal\")", "project_id": project["id"]}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "Fora do projeto"}, headers=h)

    r = await client.get(f"/api/v1/exports/tasks.xlsx?project_id={project['id']}", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert 'filename="pulse-projeto-loja-centro-' in r.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws["A1"].value == "PULSE · Projeto Loja Centro"
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=5)]
    titles = {row[0] for row in rows}
    assert titles == {"Pagar fornecedor", "'=HYPERLINK(\"http://mal\")"}  # formula kept as text
    pay = next(row for row in rows if row[0] == "Pagar fornecedor")
    assert pay[1] == "A fazer" and pay[2] == "Alta" and pay[4] == "Loja Centro" and pay[6] == "Atrasada"
    assert isinstance(pay[5], datetime) and pay[13].endswith("/tasks?task=" + pay[13].split("=")[-1])
    assert ws.auto_filter.ref.startswith("A4:")

    only_late = load_workbook(io.BytesIO((await client.get("/api/v1/exports/tasks.xlsx?deadline_state=OVERDUE", headers=h)).content)).active
    assert [r[0].value for r in only_late.iter_rows(min_row=5)] == ["Pagar fornecedor"]

    other = await _register(client, "outro.excel@pulse.dev", "Outra Excel")
    theirs = load_workbook(io.BytesIO((await client.get("/api/v1/exports/tasks.xlsx", headers=_h(other))).content)).active
    assert list(theirs.iter_rows(min_row=5)) == []
    assert (await client.get("/api/v1/exports/tasks.xlsx")).status_code == 401
