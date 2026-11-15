from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import TaskDeadlineService
from app.domain.enums import DeadlineState, RiskLevel, TaskPriority, TaskStatus
from app.domain.risk import RiskInput, TaskRiskService
from app.models.notification import Notification, TaskReminder
from app.workers.reminder_worker import process_due_reminders


async def _register_user(
    client: AsyncClient,
    email: str,
    org_name: str,
    full_name: str = "Phase04 User",
) -> dict:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": "StrongPassword123!",
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_deadline_timezone_midnight_and_date_only() -> None:
    # 2026-11-15 01:30 UTC == 2026-11-14 22:30 in America/Sao_Paulo (UTC-3)
    now_utc = datetime(2026, 11, 15, 1, 30, tzinfo=UTC)
    due_local = datetime(2026, 11, 14, 23, 30, tzinfo=ZoneInfo("America/Sao_Paulo"))

    # In America/Sao_Paulo both are Nov 14 -> TODAY
    sp_eval = TaskDeadlineService.evaluate(
        due_local, status=TaskStatus.IN_PROGRESS, now=now_utc, timezone_name="America/Sao_Paulo"
    )
    assert sp_eval.state == DeadlineState.TODAY
    assert sp_eval.days_until_due == 0

    # Date-only deadline on Nov 14 at 22:30 Sao Paulo is still TODAY (expires 23:59:59 local)
    due_date_only = datetime(2026, 11, 14, 12, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    date_only_eval = TaskDeadlineService.evaluate(
        due_date_only,
        status=TaskStatus.TODO,
        now=now_utc,
        timezone_name="America/Sao_Paulo",
        due_has_time=False,
    )
    assert date_only_eval.state == DeadlineState.TODAY

    # Cancelled task is treated as COMPLETED (no overdue alerts)
    cancelled_eval = TaskDeadlineService.evaluate(
        due_local - timedelta(days=3), status=TaskStatus.CANCELLED, now=now_utc
    )
    assert cancelled_eval.state == DeadlineState.COMPLETED


def test_risk_service_explanations_and_factors() -> None:
    assessment = TaskRiskService.calculate(
        RiskInput(
            deadline_state=DeadlineState.OVERDUE,
            priority=TaskPriority.URGENT,
            has_assignee=False,
            pending_subtasks=3,
            total_subtasks=4,
            blocked_by_count=1,
            overdue_days=2,
            is_blocked_status=True,
            project_overdue_count=4,
        )
    )
    assert assessment.level == RiskLevel.CRITICAL
    assert assessment.score == 100
    assert any("atrasada há 2 dia(s)" in r for r in assessment.reasons)
    assert any("checklist pendentes" in r for r in assessment.reasons)
    assert any("Projeto possui 4 tarefas em atraso" in r for r in assessment.reasons)


@pytest.mark.asyncio
async def test_reminders_lifecycle_worker_idempotency_and_notifications(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tokens = await _register_user(client, "notif@pulse.dev", "Notif Org")
    headers = _auth_headers(tokens)
    user_id = tokens["user"]["id"]

    # Configure preferences (validates timezone)
    bad_tz = await client.put(
        "/api/v1/notifications/preferences",
        json={"timezone": "Invalid/Zone"},
        headers=headers,
    )
    assert bad_tz.status_code == 422

    pref_res = await client.put(
        "/api/v1/notifications/preferences",
        json={
            "timezone": "America/Sao_Paulo",
            "preferred_hour": 9,
            "preferred_minute": 0,
            "offsets_days": [7, 3, 1, 0, -1],
        },
        headers=headers,
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["timezone"] == "America/Sao_Paulo"

    # Create task due in 10 days assigned to self -> generates reminders
    due_10d = (datetime.now(UTC) + timedelta(days=10)).isoformat()
    task = (
        await client.post(
            "/api/v1/tasks",
            json={
                "title": "Entrega Estratégica",
                "due_at": due_10d,
                "assignee_id": user_id,
                "priority": "HIGH",
            },
            headers=headers,
        )
    ).json()

    task_uuid = UUID(task["id"])
    rems_before = (
        await db_session.execute(
            select(TaskReminder).where(
                TaskReminder.task_id == task_uuid, TaskReminder.status == "PENDING"
            )
        )
    ).scalars().all()
    assert len(rems_before) == 5

    # Changing due_at cancels old PENDING reminders and schedules new ones
    due_4d = (datetime.now(UTC) + timedelta(days=4)).isoformat()
    upd = await client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"due_at": due_4d, "expected_version": task["version"]},
        headers=headers,
    )
    assert upd.status_code == 200

    cancelled_count = len(
        (
            await db_session.execute(
                select(TaskReminder).where(
                    TaskReminder.task_id == task_uuid, TaskReminder.status == "CANCELLED"
                )
            )
        ).scalars().all()
    )
    assert cancelled_count >= 5

    # Run worker at +2 days (3D reminder is due; 1D/TODAY/OVERDUE remain PENDING)
    future_now = datetime.now(UTC) + timedelta(days=2)
    stats1 = await process_due_reminders(db_session, now=future_now)
    assert stats1["sent"] >= 1

    # Running worker again is idempotent (no duplicate notifications)
    stats2 = await process_due_reminders(db_session, now=future_now)
    assert stats2["sent"] == 0

    notifs_res = await client.get("/api/v1/notifications", headers=headers)
    assert notifs_res.status_code == 200
    notif_data = notifs_res.json()
    assert notif_data["unread_count"] >= 1
    first_id = notif_data["items"][0]["id"]

    # Mark one read, then mark all read
    mark_one = await client.post(f"/api/v1/notifications/{first_id}/read", headers=headers)
    assert mark_one.status_code == 200
    assert mark_one.json()["is_read"] is True

    mark_all = await client.post("/api/v1/notifications/read-all", headers=headers)
    assert mark_all.status_code == 200
    assert mark_all.json()["unread_count"] == 0

    # Completing task cancels remaining PENDING reminders
    done_res = await client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"status": "DONE", "expected_version": upd.json()["version"]},
        headers=headers,
    )
    assert done_res.status_code == 200
    pending_after_done = (
        await db_session.execute(
            select(TaskReminder).where(
                TaskReminder.task_id == task_uuid, TaskReminder.status == "PENDING"
            )
        )
    ).scalars().all()
    assert len(pending_after_done) == 0

    # Reopening task reschedules reminders
    reopen_res = await client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"status": "IN_PROGRESS", "expected_version": done_res.json()["version"]},
        headers=headers,
    )
    assert reopen_res.status_code == 200
    pending_after_reopen = (
        await db_session.execute(
            select(TaskReminder).where(
                TaskReminder.task_id == task_uuid, TaskReminder.status == "PENDING"
            )
        )
    ).scalars().all()
    assert len(pending_after_reopen) >= 1


@pytest.mark.asyncio
async def test_calendar_events_digest_worker_status_and_tenant_isolation(
    client: AsyncClient,
) -> None:
    org_a = await _register_user(client, "cala@pulse.dev", "Cal Org A")
    org_b = await _register_user(client, "calb@pulse.dev", "Cal Org B")
    h_a = _auth_headers(org_a)
    h_b = _auth_headers(org_b)

    now = datetime.now(UTC)
    # Date-only deadline anchored on the user's local "today": stays TODAY regardless of
    # the hour the suite runs (the previous "now + 2h" crossed midnight after 22h local).
    sp_today_noon = datetime.now(ZoneInfo("America/Sao_Paulo")).replace(
        hour=12, minute=0, second=0, microsecond=0
    )
    await client.post(
        "/api/v1/tasks",
        json={
            "title": "Vence Hoje",
            "due_at": sp_today_noon.isoformat(),
            "due_has_time": False,
            "priority": "URGENT",
        },
        headers=h_a,
    )
    await client.post(
        "/api/v1/tasks",
        json={
            "title": "Atrasada Cal",
            "due_at": (now - timedelta(days=2)).isoformat(),
            "due_has_time": False,
        },
        headers=h_a,
    )

    start = (now - timedelta(days=1)).isoformat()
    end = (now + timedelta(days=7)).isoformat()
    events_res = await client.get(
        "/api/v1/calendar/events",
        params={"start": start, "end": end},
        headers=h_a,
    )
    assert events_res.status_code == 200
    titles = [e["title"] for e in events_res.json()]
    assert "Vence Hoje" in titles
    assert "Atrasada Cal" in titles

    # Org B does not see Org A events
    events_b = await client.get(
        "/api/v1/calendar/events",
        params={"start": start, "end": end},
        headers=h_b,
    )
    assert events_b.status_code == 200
    assert events_b.json() == []

    # Operational digest
    digest = await client.get("/api/v1/calendar/digest?period=daily", headers=h_a)
    assert digest.status_code == 200
    d_data = digest.json()
    assert len(d_data["overdue"]) == 1
    assert len(d_data["due_today"]) == 1

    # Worker status (OWNER allowed)
    ws = await client.get("/api/v1/notifications/worker-status", headers=h_a)
    assert ws.status_code == 200
    assert "pending_reminders" in ws.json()
