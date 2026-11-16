"""Private calendar link (ICS): only my tasks, valid ICS, link can be replaced/revoked."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.calendar_feed import _fold
from tests.test_whatsapp import _h, _register


def test_long_lines_are_folded() -> None:
    folded = _fold("SUMMARY:" + "Reunião " * 20)
    assert all(len(part.encode()) <= 75 for part in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == "SUMMARY:" + "Reunião " * 20


@pytest.mark.asyncio
async def test_calendar_link(client: AsyncClient, db_session: AsyncSession) -> None:
    me = await _register(client, "agenda@pulse.dev", "Org Agenda")
    h = _h(me)
    uid = me["user"]["id"]
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
    project = (await client.post("/api/v1/projects", json={"name": "Obra; Centro"}, headers=h)).json()
    await client.post("/api/v1/tasks", json={"title": "Reunião, com cliente", "due_at": tomorrow.isoformat(), "assignee_id": uid, "project_id": project["id"]}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "Pagar aluguel", "due_at": tomorrow.isoformat(), "due_has_time": False, "assignee_id": uid}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "Sem prazo", "assignee_id": uid}, headers=h)
    await client.post("/api/v1/tasks", json={"title": "De outra pessoa", "due_at": tomorrow.isoformat()}, headers=h)

    assert (await client.get("/api/v1/calendar/link", headers=h)).json() == {"active": False, "created_at": None, "url": None}
    created = (await client.post("/api/v1/calendar/link", headers=h)).json()
    assert created["active"] and created["url"].endswith(".ics") and "/api/v1/calendar/feed/" in created["url"]
    status = (await client.get("/api/v1/calendar/link", headers=h)).json()
    assert status["active"] and status["url"] is None  # secret is not shown again

    path = created["url"][created["url"].index("/api/v1/"):]
    r = await client.get(path)  # no login: calendar apps read it directly
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    ics = r.text
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "SUMMARY:Reunião\, com cliente" in ics and "Projeto: Obra\; Centro" in ics
    assert f"DTSTART:{tomorrow.strftime('%Y%m%dT%H%M%SZ')}" in ics
    assert "DTSTART;VALUE=DATE:" in ics and "Pagar aluguel" in ics
    assert "Sem prazo" not in ics and "De outra pessoa" not in ics
    assert ics.count("BEGIN:VEVENT") == 2

    # A new link replaces the old one; revoking stops it
    newer = (await client.post("/api/v1/calendar/link", headers=h)).json()
    assert (await client.get(path)).status_code == 404
    new_path = newer["url"][newer["url"].index("/api/v1/"):]
    assert (await client.get(new_path)).status_code == 200
    assert (await client.delete("/api/v1/calendar/link", headers=h)).status_code == 204
    assert (await client.get(new_path)).status_code == 404
    assert (await client.get("/api/v1/calendar/feed/inventado.ics")).status_code == 404
