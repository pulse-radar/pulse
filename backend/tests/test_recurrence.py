"""Recurring tasks: rules, next occurrence on completion, API and WhatsApp phrases."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.recurrence import InvalidRecurrence, describe, first_occurrence, next_occurrence, normalize_rule
from app.models.task import Task
from app.services.whatsapp_inbound.parser import parse_task_message
from tests.test_whatsapp import _h, _register

SP = ZoneInfo("America/Sao_Paulo")


def test_rules_and_next_dates() -> None:
    today = date(2026, 11, 15)  # Sunday
    assert next_occurrence("DAILY", today, today) == date(2026, 11, 16)
    assert next_occurrence("WEEKDAYS", date(2026, 11, 20), today) == date(2026, 11, 23)  # Fri -> Mon
    assert next_occurrence("WEEKLY:0,2", date(2026, 11, 16), today) == date(2026, 11, 18)
    assert next_occurrence("MONTHLY:31", date(2026, 1, 31), date(2026, 1, 31)) == date(2026, 2, 28)
    # completed weeks late: never schedule in the past
    assert next_occurrence("DAILY", date(2026, 11, 1), today) == today
    assert first_occurrence("WEEKLY:4", today) == date(2026, 11, 20)
    assert normalize_rule("weekly:4,3,2,1,0") == "WEEKDAYS"
    assert normalize_rule("WEEKLY:0,1,2,3,4,5,6") == "DAILY"
    assert normalize_rule("") is None
    with pytest.raises(InvalidRecurrence):
        normalize_rule("MONTHLY:40")
    assert describe("WEEKLY:0,2,4") == "Toda segunda, quarta e sexta"
    assert describe("WEEKLY:5") == "Todo sábado"
    assert describe("MONTHLY:5") == "Todo mês no dia 5"


@pytest.mark.parametrize(
    ("message", "title", "rule", "due"),
    [
        ("toda segunda 9h reunião de equipe", "Reunião de equipe", "WEEKLY:0", "2026-11-16 09:00"),
        ("todo dia 5 pagar aluguel", "Pagar aluguel", "MONTHLY:5", "2026-12-05"),
        ("dias úteis 8h abrir o caixa", "Abrir o caixa", "WEEKDAYS", "2026-11-16 08:00"),
        ("todas as segundas e quartas às 14h treino", "Treino", "WEEKLY:0,2", "2026-11-16 14:00"),
        ("todo dia 18h fechar o caixa", "Fechar o caixa", "DAILY", "2026-11-15 18:00"),
        ("todo dia 8h abrir a loja", "Abrir a loja", "DAILY", "2026-11-16 08:00"),
        ("toda sexta-feira 17h backup", "Backup", "WEEKLY:4", "2026-11-20 17:00"),
    ],
)
def test_whatsapp_recurring_phrases(message, title, rule, due) -> None:
    now = datetime(2026, 11, 15, 10, 0, tzinfo=SP)
    p = parse_task_message(message, now)
    assert p.title == title and p.recurrence == rule
    fmt = "%Y-%m-%d %H:%M" if p.due_has_time else "%Y-%m-%d"
    assert p.due_local.strftime(fmt) == due


def _utc(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@pytest.mark.asyncio
async def test_completing_a_recurring_task_creates_the_next(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "recorrente@pulse.dev", "Org Rec")
    h = _h(tokens)
    uid = tokens["user"]["id"]
    due = datetime.now(SP).replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=1)
    r = await client.post(
        "/api/v1/tasks",
        json={"title": "Reunião semanal", "due_at": due.isoformat(), "assignee_id": uid, "recurrence": "weekly:" + str(due.weekday()), "priority": "HIGH"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["recurrence"] == f"WEEKLY:{due.weekday()}" and first["recurrence_label"].startswith("Tod")

    done = await client.patch(
        f"/api/v1/tasks/{first['id']}", json={"status": "DONE", "expected_version": first["version"]}, headers=h
    )
    assert done.status_code == 200, done.text
    tasks = list((await db_session.execute(select(Task).where(Task.title == "Reunião semanal"))).scalars())
    assert len(tasks) == 2
    nxt = next(t for t in tasks if str(t.id) != first["id"])
    assert nxt.status == "TODO" and nxt.recurrence == first["recurrence"] and nxt.priority == "HIGH"
    assert _utc(nxt.due_at).astimezone(SP) == due + timedelta(days=7)

    # reopening and completing again does not create a duplicate
    reopened = await client.patch(
        f"/api/v1/tasks/{first['id']}", json={"status": "TODO", "expected_version": done.json()["version"]}, headers=h
    )
    await client.patch(
        f"/api/v1/tasks/{first['id']}", json={"status": "DONE", "expected_version": reopened.json()["version"]}, headers=h
    )
    assert await db_session.scalar(select(func.count(Task.id)).where(Task.title == "Reunião semanal")) == 2

    # Kanban move to DONE also rolls the series forward
    moved = await client.post(
        f"/api/v1/tasks/{nxt.id}/move", json={"status": "DONE", "position": 0, "expected_version": nxt.version}, headers=h
    )
    assert moved.status_code == 200, moved.text
    assert await db_session.scalar(select(func.count(Task.id)).where(Task.title == "Reunião semanal")) == 3


@pytest.mark.asyncio
async def test_recurring_without_date_and_clearing(client: AsyncClient) -> None:
    tokens = await _register(client, "semdata@pulse.dev", "Org Sem Data")
    h = _h(tokens)
    r = await client.post("/api/v1/tasks", json={"title": "Conferir estoque", "recurrence": "MONTHLY:5"}, headers=h)
    task = r.json()
    assert task["due_at"] is not None and task["due_has_time"] is False
    assert datetime.fromisoformat(task["due_at"]).astimezone(SP).day == 5

    bad = await client.post("/api/v1/tasks", json={"title": "X y", "recurrence": "TODA HORA"}, headers=h)
    assert bad.status_code == 422

    cleared = await client.patch(
        f"/api/v1/tasks/{task['id']}", json={"clear_recurrence": True, "expected_version": task["version"]}, headers=h
    )
    assert cleared.json()["recurrence"] is None
