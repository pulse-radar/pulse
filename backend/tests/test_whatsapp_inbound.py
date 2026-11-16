"""Messages sent to the PULSE number: parsing, task creation, commands, safety."""

from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Membership
from app.models.task import Task, TaskAssignee
from app.models.user import User
from app.models.whatsapp import WhatsAppInboundMessage
from app.services.whatsapp_inbound.parser import parse_task_message
from app.services.whatsapp_inbound.service import WhatsAppInboundService, phone_candidates
from tests.test_whatsapp import _h, _last_code, _register, gateway  # noqa: F401

SP = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 11, 15, 10, 0, tzinfo=SP)  # Sunday


@pytest.mark.parametrize(
    ("message", "title", "due", "has_time", "priority"),
    [
        ("dia 10/12 reunião as 14 horas na sala de reunião", "Reunião na sala de reunião", "2026-12-10 14:00", True, "MEDIUM"),
        ("amanhã 9h ligar para o fornecedor urgente", "Ligar para o fornecedor", "2026-11-16 09:00", True, "URGENT"),
        ("enviar proposta sexta", "Enviar proposta", "2026-11-20", False, "MEDIUM"),
        ("Me lembra de pagar o boleto da internet dia 20", "Pagar o boleto da internet", "2026-11-20", False, "MEDIUM"),
        ("Reunião com cliente X 10 de dezembro às 15:30", "Reunião com cliente X", "2026-12-10 15:30", True, "MEDIUM"),
        ("às 3 da tarde call com o time de vendas", "Call com o time de vendas", "2026-11-15 15:00", True, "MEDIUM"),
        ("Tarefa: revisar contrato até quinta-feira, importante", "Revisar contrato", "2026-11-19", False, "HIGH"),
        ("relatório 05/01 meio-dia", "Relatório", "2027-01-05 12:00", True, "MEDIUM"),
        ("depois de amanhã entregar orçamento 14h30", "Entregar orçamento", "2026-11-17 14:30", True, "MEDIUM"),
        ("às 8 abrir a loja", "Abrir a loja", "2026-11-16 08:00", True, "MEDIUM"),
        ("comprar café", "Comprar café", None, False, "MEDIUM"),
        ("Viagem para Fortaleza marcada dia 28/11/2016 as 14:40.", "Viagem para Fortaleza marcada", "2026-11-28 14:40", True, "MEDIUM"),
        ("prova 03/02/26 às 8h", "Prova", "2026-02-03 08:00", True, "MEDIUM"),
        ("renovar alvará 15/03/2027", "Renovar alvará", "2027-03-15", False, "MEDIUM"),
    ],
)
def test_parser_portuguese(message, title, due, has_time, priority) -> None:
    p = parse_task_message(message, NOW)
    assert p.title == title
    assert p.priority == priority
    assert p.due_has_time is has_time
    if due is None:
        assert p.due_local is None
    else:
        fmt = "%Y-%m-%d %H:%M" if has_time else "%Y-%m-%d"
        assert p.due_local.strftime(fmt) == due


def test_brazilian_ninth_digit_candidates() -> None:
    assert "5511987654321" in phone_candidates("551187654321")
    assert "551187654321" in phone_candidates("5511987654321")
    assert phone_candidates("351912345678") == ["351912345678"]


async def _verified_admin(client: AsyncClient, gateway, email: str) -> dict:
    tokens = await _register(client, email, f"Org {email}")
    await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=_h(tokens))
    r = await client.post("/api/v1/whatsapp/me/verify", json={"code": _last_code(gateway)}, headers=_h(tokens))
    assert r.json()["verified"] is True
    return tokens


@pytest.mark.asyncio
async def test_message_creates_task_and_commands(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    tokens = await _verified_admin(client, gateway, "zapin@pulse.dev")
    svc = WhatsAppInboundService(db_session, "https://pulse.test")
    now = NOW.astimezone(UTC)

    # The legacy JID without the 9th digit still matches the confirmed number
    res = await svc.handle(
        phone="551187654321", message_id="m1", text="dia 10/12 reunião as 14 horas na sala de reunião", now=now
    )
    assert res.kind == "TASK"
    assert "✅ Tarefa criada: *Reunião na sala de reunião*" in res.reply
    assert "qui, 10/12 às 14:00" in res.reply

    task = await db_session.get(Task, res.task_id)
    assert task.title == "Reunião na sala de reunião"
    assert task.organization_id == UUID(tokens["organization"]["id"])
    due = task.due_at if task.due_at.tzinfo else task.due_at.replace(tzinfo=UTC)  # SQLite drops tzinfo
    assert due.astimezone(SP).strftime("%d/%m %H:%M") == "10/12 14:00"
    assignee = await db_session.scalar(select(TaskAssignee.user_id).where(TaskAssignee.task_id == task.id))
    assert str(assignee) == tokens["user"]["id"]

    # Same WhatsApp message delivered twice -> only one task
    dup = await svc.handle(phone="5511987654321", message_id="m1", text="dia 10/12 reunião", now=now)
    assert dup.reply is None and dup.kind == "DUPLICATE"
    assert await db_session.scalar(select(func.count(Task.id))) == 1

    # It shows in the app's task list too
    listed = (await client.get("/api/v1/tasks", headers=_h(tokens))).json()
    titles = [t["title"] for t in (listed["items"] if isinstance(listed, dict) else listed)]
    assert "Reunião na sala de reunião" in titles

    help_ = await svc.handle(phone="5511987654321", message_id="m2", text="ajuda", now=now)
    assert "dia 10/12 reunião às 14h" in help_.reply

    await svc.handle(phone="5511987654321", message_id="m3", text="hoje 18h fechar o caixa", now=now)
    today = await svc.handle(phone="5511987654321", message_id="m4", text="Hoje", now=now)
    assert today.kind == "TODAY" and "Fechar o caixa às 18:00" in today.reply

    undo = await svc.handle(phone="5511987654321", message_id="m5", text="desfazer", now=now)
    assert undo.reply == "🗑️ Tarefa apagada: *Fechar o caixa*"
    assert await db_session.scalar(select(func.count(Task.id))) == 1


@pytest.mark.asyncio
async def test_strangers_and_non_admins_are_not_served(
    client: AsyncClient, db_session: AsyncSession, gateway
) -> None:
    svc = WhatsAppInboundService(db_session, "https://pulse.test")
    stranger = await svc.handle(phone="5521999990000", message_id="s1", text="dia 10/12 reunião")
    assert stranger.reply is None and stranger.kind == "UNKNOWN"
    assert await db_session.scalar(select(func.count(WhatsAppInboundMessage.id))) == 0

    tokens = await _verified_admin(client, gateway, "rebaixado@pulse.dev")
    # Demoted to read-only VIEWER in their only workspace -> no task, polite answer
    membership = await db_session.scalar(
        select(Membership).where(Membership.user_id == UUID(tokens["user"]["id"]))
    )
    membership.role = "VIEWER"
    await db_session.flush()
    res = await svc.handle(phone="5511987654321", message_id="n1", text="amanhã 9h teste")
    assert res.task_id is None and "somente leitura" in res.reply
    assert await db_session.scalar(select(func.count(Task.id))) == 0


@pytest.mark.asyncio
async def test_inbound_rate_limit(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    await _verified_admin(client, gateway, "flood@pulse.dev")
    svc = WhatsAppInboundService(db_session, "https://pulse.test")
    for i in range(30):
        await svc.handle(phone="5511987654321", message_id=f"f{i}", text="ajuda")
    blocked = await svc.handle(phone="5511987654321", message_id="f-last", text="amanhã reunião")
    assert blocked.reply is None and blocked.kind == "IGNORED"
    user = await db_session.scalar(select(User).where(User.email == "flood@pulse.dev"))
    assert user.whatsapp_org_id is not None


def test_past_year_is_reported_as_corrected() -> None:
    p = parse_task_message("Viagem para Fortaleza marcada dia 28/11/2016 as 14:40", NOW)
    assert p.corrected_year == 2016 and p.due_local.year == 2026
    assert parse_task_message("renovar alvará 15/03/2027", NOW).corrected_year is None


@pytest.mark.asyncio
async def test_feito_completes_tasks(client: AsyncClient, db_session: AsyncSession, gateway) -> None:
    from datetime import timedelta

    from app.services.whatsapp import process_whatsapp_deliveries
    from app.workers.reminder_worker import process_due_reminders

    tokens = await _verified_admin(client, gateway, "feito@pulse.dev")
    uid = tokens["user"]["id"]
    h = _h(tokens)
    # Fixed local times on a fixed day: the test must not depend on the hour it runs.
    day = (datetime.now(SP) + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
    now = day.replace(hour=8).astimezone(UTC)
    due_a, due_b = day.replace(hour=15), day.replace(hour=16)
    a = (await client.post("/api/v1/tasks", json={"title": "Pagar fornecedor", "due_at": due_a.isoformat(), "assignee_id": uid}, headers=h)).json()
    b = (await client.post("/api/v1/tasks", json={"title": "Enviar nota fiscal", "due_at": due_b.isoformat(), "assignee_id": uid}, headers=h)).json()
    svc = WhatsAppInboundService(db_session, "https://pulse.test")

    nothing = await svc.handle(phone="5511987654321", message_id="d0", text="feito", now=now)
    assert "Não sei qual tarefa" in nothing.reply

    # "hoje" is numbered; "feito 2" completes the second one
    listing = await svc.handle(phone="5511987654321", message_id="d1", text="hoje", now=now)
    assert "*1.* Pagar fornecedor" in listing.reply and "*2.* Enviar nota fiscal" in listing.reply
    done2 = await svc.handle(phone="5511987654321", message_id="d2", text="Feito 2", now=now)
    assert done2.reply == "✅ Concluída: *Enviar nota fiscal*. Bom trabalho! 🎉"
    assert (await db_session.get(Task, UUID(b["id"]))).status == "DONE"

    # Reminder sent over WhatsApp -> plain "feito" (or quoting it) completes that task
    gateway.sent.clear()
    await process_due_reminders(db_session, now=day.replace(hour=9, minute=30).astimezone(UTC))
    await process_whatsapp_deliveries(db_session, gateway, frontend_url="x", limit=50)
    assert any("Pagar fornecedor" in t for _, t in gateway.sent)
    done1 = await svc.handle(phone="5511987654321", message_id="d3", text="feito", now=now, quoted_id="m1")
    assert "Pagar fornecedor" in done1.reply
    assert (await db_session.get(Task, UUID(a["id"]))).status == "DONE"
    again = await svc.handle(phone="5511987654321", message_id="d4", text="feito 1", now=now)
    assert "Não encontrei a tarefa 1" in again.reply


@pytest.mark.asyncio
async def test_photos_and_documents_become_task_attachments(
    client: AsyncClient, db_session: AsyncSession, gateway, monkeypatch
) -> None:
    from datetime import timedelta

    from app.integrations.whatsapp.base import InboundMedia
    from app.models.task import TaskAttachment
    from app.services.whatsapp import process_whatsapp_deliveries
    from app.services.whatsapp_inbound import service as inbound
    from app.workers.reminder_worker import process_due_reminders
    from tests.test_attachments import PDF, png
    from tests.test_member_profile import MemoryStorage

    storage = MemoryStorage()
    monkeypatch.setattr(inbound, "get_storage_provider", lambda: storage)
    tokens = await _verified_admin(client, gateway, "foto.zap@pulse.dev")
    uid, h = tokens["user"]["id"], _h(tokens)
    svc = WhatsAppInboundService(db_session, "https://pulse.test")
    now = NOW.astimezone(UTC)
    phone = "5511987654321"

    async def files_of(task_id) -> list[str]:
        rows = await db_session.scalars(
            select(TaskAttachment.file_name).where(TaskAttachment.task_id == task_id, TaskAttachment.deleted_at.is_(None))
        )
        return sorted(rows)

    # Nothing to attach to yet: explain how to send it
    lost = await svc.handle(phone=phone, message_id="f0", text="", now=now, media=InboundMedia("foto.jpg", png()))
    assert lost.kind == "MEDIA_UNMATCHED" and "legenda" in lost.reply and storage.files == {}

    # Photo with caption -> task from the caption + the photo attached (stored in the storage, not in the DB)
    res = await svc.handle(
        phone=phone, message_id="f1", text="nota fiscal do fornecedor sexta", now=now, media=InboundMedia("foto-whatsapp-1.png", png())
    )
    assert res.kind == "TASK" and "✅ Tarefa criada: *Nota fiscal do fornecedor*" in res.reply and "📎 Anexo salvo" in res.reply
    assert await files_of(res.task_id) == ["foto-whatsapp-1.png"] and len(storage.files) == 1

    # A second file right after, without caption -> same task
    follow = await svc.handle(phone=phone, message_id="f2", text="", now=now + timedelta(minutes=5), media=InboundMedia("boleto.pdf", PDF))
    assert follow.kind == "ATTACHMENT" and "*Nota fiscal do fornecedor*" in follow.reply
    assert await files_of(res.task_id) == ["boleto.pdf", "foto-whatsapp-1.png"]
    # The same WhatsApp message delivered twice is ignored
    assert (await svc.handle(phone=phone, message_id="f2", text="", now=now, media=InboundMedia("boleto.pdf", PDF))).kind == "DUPLICATE"

    # Rejected file types never undo the task; too large files are refused before downloading
    exe = await svc.handle(phone=phone, message_id="f3", text="instalar programa amanhã", now=now, media=InboundMedia("setup.exe", b"MZ\x90\x00bin"))
    assert exe.kind == "TASK" and "⚠️ O anexo não foi salvo" in exe.reply
    assert await db_session.get(Task, exe.task_id) is not None and await files_of(exe.task_id) == []
    big = await svc.handle(phone=phone, message_id="f4", text="", now=now, media=InboundMedia("video.mp4", None, too_large=True))
    assert big.kind == "MEDIA_REJECTED" and "10 MB" in big.reply

    # Replying to a reminder with a photo attaches it to that reminder's task
    day = (datetime.now(SP) + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
    t = (await client.post("/api/v1/tasks", json={"title": "Vistoria da loja", "due_at": day.replace(hour=15).isoformat(), "assignee_id": uid}, headers=h)).json()
    gateway.sent.clear()
    await process_due_reminders(db_session, now=day.replace(hour=9, minute=30).astimezone(UTC))
    await process_whatsapp_deliveries(db_session, gateway, frontend_url="x", limit=50)
    quoted = next(i for i, (_, text) in enumerate(gateway.sent, start=1) if "Vistoria da loja" in text)
    later = day.replace(hour=10).astimezone(UTC)
    reply = await svc.handle(
        phone=phone, message_id="f5", text="", now=later, quoted_id=f"m{quoted}", media=InboundMedia("vistoria.png", png())
    )
    assert reply.kind == "ATTACHMENT" and "*Vistoria da loja*" in reply.reply
    assert await files_of(UUID(t["id"])) == ["vistoria.png"]
    # It is listed in the task's "Anexos" in the app
    listed = (await client.get(f"/api/v1/tasks/{t['id']}/attachments", headers=h)).json()
    assert [a["file_name"] for a in listed] == ["vistoria.png"] and listed[0]["is_image"] is True
