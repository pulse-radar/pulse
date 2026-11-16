"""Weekly management report: content, schedule (once, on the chosen day/hour), channels."""

from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Membership
from app.services.weekly_report import build_report, process_weekly_reports
from tests.test_whatsapp import FakeGateway, _h, _register

SP = ZoneInfo("America/Sao_Paulo")


class Outbox:
    name = "capture"

    def __init__(self) -> None:
        self.sent = []

    async def send(self, message) -> None:
        self.sent.append(message)


def _next(weekday: int, hour: int, minute: int = 0) -> datetime:
    now = datetime.now(SP)
    d = now + timedelta(days=(weekday - now.weekday()) % 7)
    return d.replace(hour=hour, minute=minute, second=0, microsecond=0)


async def _org_with_work(client: AsyncClient, db_session: AsyncSession, email: str, org: str) -> dict:
    tokens = await _register(client, email, org)
    h = _h(tokens)
    uid = tokens["user"]["id"]
    now = datetime.now(UTC)
    for title, hours in (("Atrasada", -30), ("Próxima", 48), ("Bem longe", 24 * 20)):
        await client.post("/api/v1/tasks", json={"title": title, "due_at": (now + timedelta(hours=hours)).isoformat(), "assignee_id": uid}, headers=h)
    for title, hours in (("Entregue no prazo", 24), ("Entregue atrasada", -24)):
        t = (await client.post("/api/v1/tasks", json={"title": title, "due_at": (now + timedelta(hours=hours)).isoformat(), "assignee_id": uid}, headers=h)).json()
        await client.patch(f"/api/v1/tasks/{t['id']}", json={"status": "DONE", "expected_version": t["version"]}, headers=h)
    return tokens


@pytest.mark.asyncio
async def test_report_content(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _org_with_work(client, db_session, "relatorio@pulse.dev", "Org Relatório")
    report = await build_report(db_session, UUID(tokens["organization"]["id"]))
    assert {x.title for x in report.done} == {"Entregue no prazo", "Entregue atrasada"}
    assert [x.title for x in report.overdue] == ["Atrasada"]
    assert [x.title for x in report.next_week] == ["Próxima"]
    assert report.created == 5 and report.punctuality == 50
    assert report.people and report.people[0]["done"] == 2

    preview = await client.get("/api/v1/weekly-report/preview", headers=_h(tokens))
    assert preview.status_code == 200 and "Relatório semanal" in preview.text
    assert "Entregue atrasada <span" in preview.text and "(com atraso)" in preview.text


@pytest.mark.asyncio
async def test_schedule_sends_once_on_the_chosen_day(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _org_with_work(client, db_session, "agenda@pulse.dev", "Org Agenda")
    empty = await _register(client, "vazia@pulse.dev", "Org Vazia")  # no tasks -> nothing sent
    outbox = Outbox()
    friday_16 = _next(4, 16).astimezone(UTC)
    friday_17 = _next(4, 17, 5).astimezone(UTC)
    thursday = _next(3, 18).astimezone(UTC)

    assert (await process_weekly_reports(db_session, email_sender=outbox, gateway=None, now=thursday))["reports"] == 0
    assert (await process_weekly_reports(db_session, email_sender=outbox, gateway=None, now=friday_16))["reports"] == 0
    await process_weekly_reports(db_session, email_sender=outbox, gateway=None, now=friday_17)
    assert [m.to for m in outbox.sent] == ["agenda@pulse.dev"]
    assert outbox.sent[0].subject.startswith("PULSE · Relatório semanal")
    await process_weekly_reports(db_session, email_sender=outbox, gateway=None, now=friday_17 + timedelta(hours=2))
    assert len(outbox.sent) == 1  # once per day
    assert empty

    # Monday 8h + WhatsApp only, to the general group when it exists
    h = _h(tokens)
    r = await client.put("/api/v1/weekly-report/settings", json={"weekday": 0, "hour": 8, "send_email": False, "send_whatsapp": True}, headers=h)
    assert r.status_code == 200 and r.json()["weekday"] == 0 and r.json()["recipients"] == ["agenda@pulse.dev"]
    gateway = FakeGateway()
    from app.models.whatsapp import WhatsAppGroupLink

    db_session.add(
        WhatsAppGroupLink(
            organization_id=UUID(tokens["organization"]["id"]),
            target_type="ORGANIZATION",
            target_id=UUID(tokens["organization"]["id"]),
            group_jid="120363999@g.us",
            group_name="Gestores",
        )
    )
    await db_session.flush()
    stats = await process_weekly_reports(db_session, email_sender=outbox, gateway=gateway, now=_next(0, 8, 30).astimezone(UTC))
    assert stats["whatsapp"] == 1 and gateway.sent[0][0] == "120363999@g.us"
    assert "*PULSE — Relatório semanal*" in gateway.sent[0][1] and len(outbox.sent) == 1


@pytest.mark.asyncio
async def test_send_now_and_admin_only(client: AsyncClient, db_session: AsyncSession, monkeypatch) -> None:
    from app.api.v1 import weekly_report as api

    tokens = await _org_with_work(client, db_session, "agora@pulse.dev", "Org Agora")
    outbox = Outbox()
    monkeypatch.setattr(api, "get_email_sender", lambda: outbox)
    r = await client.post("/api/v1/weekly-report/send-now", headers=_h(tokens))
    assert r.status_code == 200 and r.json()["emails"] == 1 and outbox.sent[0].to == "agora@pulse.dev"

    await db_session.execute(update(Membership).where(Membership.user_id == UUID(tokens["user"]["id"])).values(role="MEMBER"))
    await db_session.flush()
    assert (await client.get("/api/v1/weekly-report/settings", headers=_h(tokens))).status_code == 403
