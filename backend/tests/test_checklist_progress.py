"""Checklist evolution (due date, required items) and derived progress."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import ActivityLog
from tests.test_whatsapp import _h, _register


async def _task(client: AsyncClient, h: dict, **extra) -> dict:
    r = await client.post("/api/v1/tasks", json={"title": "Implantar sistema", **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.asyncio
async def test_progress_is_derived_from_checklist(client: AsyncClient) -> None:
    tokens = await _register(client, "progresso@pulse.dev", "Org Progresso")
    h = _h(tokens)
    task = await _task(client, h)
    assert task["progress_percent"] is None  # no checklist -> no invented percentage

    items = []
    for title in ("Configurar ambiente", "Criar banco", "Testar"):
        r = await client.post(f"/api/v1/tasks/{task['id']}/checklist", json={"title": title}, headers=h)
        assert r.status_code == 201, r.text
        items.append(r.json())
    get = lambda: client.get(f"/api/v1/tasks/{task['id']}", headers=h)  # noqa: E731
    assert (await get()).json()["progress_percent"] == 0

    await client.patch(f"/api/v1/tasks/{task['id']}/checklist/{items[0]['id']}", json={"is_completed": True}, headers=h)
    assert (await get()).json()["progress_percent"] == 33
    for it in items[1:]:
        await client.patch(f"/api/v1/tasks/{task['id']}/checklist/{it['id']}", json={"is_completed": True}, headers=h)
    data = (await get()).json()
    assert data["progress_percent"] == 100 and data["status"] == "TODO"  # progress never changes status

    reopened = await client.patch(f"/api/v1/tasks/{task['id']}/checklist/{items[0]['id']}", json={"is_completed": False}, headers=h)
    assert reopened.json()["completed_at"] is None
    assert (await get()).json()["progress_percent"] == 67

    listed = (await client.get("/api/v1/tasks", headers=h)).json()["items"]
    assert next(t for t in listed if t["id"] == task["id"])["progress_percent"] == 67


@pytest.mark.asyncio
async def test_required_items_block_completion(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "obrigatorio@pulse.dev", "Org Obrigatório")
    h = _h(tokens)
    task = await _task(client, h)
    req = (
        await client.post(
            f"/api/v1/tasks/{task['id']}/checklist",
            json={"title": "Aprovação do cliente", "is_required": True, "due_date": "2026-12-01"},
            headers=h,
        )
    ).json()
    assert req["is_required"] is True and req["due_date"] == "2026-12-01"

    blocked = await client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "DONE", "expected_version": task["version"]}, headers=h)
    assert blocked.status_code == 409 and blocked.json()["code"] == "CHECKLIST_REQUIRED_OPEN"
    moved = await client.post(f"/api/v1/tasks/{task['id']}/move", json={"status": "DONE", "position": 0, "expected_version": task["version"]}, headers=h)
    assert moved.status_code == 409

    # Admin can override explicitly (same rule as dependencies)
    override = await client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "DONE", "override_blocked": True, "expected_version": task["version"]}, headers=h
    )
    assert override.status_code == 200
    reopen = await client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "TODO", "expected_version": override.json()["version"]}, headers=h)

    done_item = await client.patch(f"/api/v1/tasks/{task['id']}/checklist/{req['id']}", json={"is_completed": True}, headers=h)
    assert done_item.json()["is_completed"] is True
    ok = await client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "DONE", "expected_version": reopen.json()["version"]}, headers=h)
    assert ok.status_code == 200

    cleared = await client.patch(
        f"/api/v1/tasks/{task['id']}/checklist/{req['id']}", json={"clear_due_date": True, "is_required": False}, headers=h
    )
    assert cleared.json()["due_date"] is None and cleared.json()["is_required"] is False

    actions = set((await db_session.execute(select(ActivityLog.action))).scalars())
    assert {"CHECKLIST_ITEM_COMPLETED", "CHECKLIST_ITEM_UPDATED"} <= actions


@pytest.mark.asyncio
async def test_dashboard_counters_and_isolation(client: AsyncClient) -> None:
    tokens = await _register(client, "painel.dash@pulse.dev", "Org Dash")
    h = _h(tokens)
    a = await _task(client, h, status="IN_PROGRESS")
    b = await _task(client, h, status="BLOCKED")
    c = await _task(client, h)
    await client.patch(f"/api/v1/tasks/{c['id']}", json={"status": "DONE", "expected_version": c["version"]}, headers=h)
    counts = (await client.get("/api/v1/dashboard/summary", headers=h)).json()["counts"]
    assert counts["in_progress"] == 1 and counts["blocked"] == 1 and counts["completed_today"] == 1
    assert counts["completed_total"] == 1 and counts["total_open"] == 2  # existing counters unchanged
    assert a and b

    other = await _register(client, "outro.dash@pulse.dev", "Outra Dash")
    assert (await client.get(f"/api/v1/tasks/{a['id']}/checklist", headers=_h(other))).status_code == 404
