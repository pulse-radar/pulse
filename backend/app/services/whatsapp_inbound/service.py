"""Messages sent TO the PULSE WhatsApp number: create tasks, list today's, undo.

Only numbers confirmed in PULSE (and owned by workspace owners/admins) are served.
Anyone else is ignored silently: never reply to strangers (keeps the number safe).
"""

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import TaskPriority, TaskStatus
from app.models.organization import Membership, Organization
from app.models.task import Task, TaskAssignee
from app.models.user import User
from app.models.whatsapp import WhatsAppInboundMessage
from app.schemas.task import TaskCreate
from app.services.whatsapp import INDIVIDUAL_ROLES
from app.services.whatsapp_inbound.parser import _fold, parse_task_message

logger = logging.getLogger("pulse.whatsapp.inbound")

MAX_PER_HOUR = 30
DONE_RE = re.compile(r"^(?:feito|feita|concluido|concluida|conclui|pronto|finalizado|finalizada|ok feito|ja fiz)(?: (\d{1,2}))?$")
YES_WORDS = frozenset({"sim", "s", "confirmo", "confirmar", "sim confirmo", "aceito", "ok sim"})
NO_WORDS = frozenset({"nao", "n", "nao quero", "recuso"})
UNDO_WINDOW = timedelta(hours=24)
WEEKDAYS_PT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
PRIORITY_PT = {"URGENT": "⚡ Urgente", "HIGH": "🔺 Prioridade alta", "LOW": "🔻 Prioridade baixa"}

HELP_TEXT = (
    "🤖 *PULSE no WhatsApp*\n"
    "Mande uma mensagem e eu crio a tarefa para você. Exemplos:\n"
    "• _dia 10/12 reunião às 14h na sala de reunião_\n"
    "• _amanhã 9h ligar para o fornecedor urgente_\n"
    "• _enviar proposta sexta_\n\n"
    "Comandos:\n"
    "• *hoje* — o que vence hoje e o que está atrasado\n"
    "• *feito* — conclui a tarefa do lembrete (responda em cima dele) ou *feito 2* da lista de *hoje*\n"
    "• *desfazer* — apaga a última tarefa criada por aqui\n"
    "• *ajuda* — esta mensagem"
)


@dataclass
class InboundResult:
    reply: str | None
    kind: str
    task_id: UUID | None = None


def phone_candidates(phone: str) -> list[str]:
    """Brazilian mobiles may come with or without the 9th digit."""
    phone = re.sub(r"\D", "", phone)
    out = [phone]
    if phone.startswith("55"):
        if len(phone) == 12:  # 55 + DDD + 8 digits -> add the 9
            out.append(phone[:4] + "9" + phone[4:])
        elif len(phone) == 13 and phone[4] == "9":
            out.append(phone[:4] + phone[5:])
    return out


def _fmt_due(task: Task, tz) -> str:
    if task.due_at is None:
        return "sem prazo"
    due = (task.due_at if task.due_at.tzinfo else task.due_at.replace(tzinfo=UTC)).astimezone(tz)
    base = f"{WEEKDAYS_PT[due.weekday()]}, {due:%d/%m}"
    return f"{base} às {due:%H:%M}" if task.due_has_time else f"{base} (dia todo)"


class WhatsAppInboundService:
    def __init__(self, session: AsyncSession, frontend_url: str) -> None:
        self.session = session
        self.frontend_url = frontend_url.rstrip("/")

    async def _find_user(self, phone: str) -> User | None:
        return await self.session.scalar(
            select(User).where(
                User.whatsapp_phone.in_(phone_candidates(phone)),
                User.whatsapp_verified_at.is_not(None),
                User.is_active.is_(True),
            )
        )

    async def _workspace(self, user: User) -> tuple[UUID, str] | None:
        """Workspace for this user's WhatsApp tasks: the one where the number was confirmed."""
        rows = (
            await self.session.execute(
                select(Membership.organization_id, Membership.role, Organization.default_timezone)
                .join(Organization, Organization.id == Membership.organization_id)
                .where(
                    Membership.user_id == user.id,
                    Membership.is_active.is_(True),
                    Organization.is_active.is_(True),
                )
                .order_by(Membership.created_at.asc())
            )
        ).all()
        allowed = [(org_id, tz) for org_id, role, tz in rows if role in INDIVIDUAL_ROLES]
        for org_id, tz in allowed:
            if org_id == user.whatsapp_org_id:
                return org_id, tz or user.timezone
        return (allowed[0][0], allowed[0][1] or user.timezone) if allowed else None

    async def _record(self, message_id: str, user: User | None, org_id, result: InboundResult) -> None:
        """Raises IntegrityError on a concurrent duplicate: the caller's transaction rolls back."""
        self.session.add(
            WhatsAppInboundMessage(
                message_id=message_id[:128],
                user_id=user.id if user else None,
                organization_id=org_id,
                task_id=result.task_id,
                kind=result.kind,
            )
        )
        await self.session.flush()

    async def handle(
        self, *, phone: str, message_id: str, text: str, now: datetime | None = None, quoted_id: str | None = None
    ) -> InboundResult:
        now = now or datetime.now(UTC)
        seen = await self.session.scalar(
            select(WhatsAppInboundMessage.id).where(WhatsAppInboundMessage.message_id == message_id[:128])
        )
        if seen:
            return InboundResult(None, "DUPLICATE")

        command = re.sub(r"[^a-z0-9 ]", "", _fold(text)).strip()
        if command in YES_WORDS or command in NO_WORDS:
            from app.services.member_profile import confirm_reply

            confirmed = await confirm_reply(self.session, phone_candidates(phone), accept=command in YES_WORDS)
            if confirmed is not None:
                who, org_name = confirmed
                first = who.full_name.split()[0] if who.full_name else ""
                if command in YES_WORDS:
                    reply = (
                        f"✅ Pronto, {first}! A partir de agora você recebe aqui os lembretes das suas tarefas"
                        + (f" do *{org_name}*" if org_name else "")
                        + ".\n\nVocê também pode me mandar tarefas, ex.: _amanhã 9h ligar para o cliente_. "
                        "Envie *ajuda* para ver os comandos."
                    )
                    result = InboundResult(reply, "CONFIRM")
                else:
                    result = InboundResult("Tudo bem, não vou enviar mensagens para este número. 👍", "DECLINE")
                await self._record(message_id, who, None, result)
                return result

        user = await self._find_user(phone)
        if user is None:
            return InboundResult(None, "UNKNOWN")  # strangers: ignore, do not record

        recent = await self.session.scalar(
            select(func.count(WhatsAppInboundMessage.id)).where(
                WhatsAppInboundMessage.user_id == user.id,
                WhatsAppInboundMessage.created_at >= now - timedelta(hours=1),
            )
        )
        if int(recent or 0) >= MAX_PER_HOUR:
            result = InboundResult(None, "IGNORED")
            await self._record(message_id, user, None, result)
            return result

        workspace = await self._workspace(user)
        if workspace is None:
            result = InboundResult(
                "Seu número está confirmado, mas seu acesso no PULSE é somente leitura. "
                "Peça para um administrador criar as tarefas.",
                "IGNORED",
            )
            await self._record(message_id, user, None, result)
            return result
        org_id, tz_name = workspace
        tz = resolve_zoneinfo(tz_name)

        if command in YES_WORDS | NO_WORDS:
            result = InboundResult("Não há nenhuma confirmação pendente para este número. Envie *ajuda*.", "HELP")
        elif command in {"ajuda", "help", "menu", "comandos", "oi", "ola"} or not text.strip():
            result = InboundResult(HELP_TEXT, "HELP")
        elif DONE_RE.match(command):
            m = DONE_RE.match(command)
            result = await self._complete(user, org_id, tz, now, int(m.group(1)) if m.group(1) else None, quoted_id)
        elif command in {"desfazer", "cancelar", "apagar", "desfaz"}:
            result = await self._undo(user, org_id, now)
        elif command in {"hoje", "tarefas", "minhas tarefas", "tarefas de hoje", "pendencias"}:
            result = await self._today(user, org_id, tz, now)
        else:
            result = await self._create(user, org_id, tz, text, now)

        await self._record(message_id, user, org_id, result)
        return result

    async def _create(self, user: User, org_id: UUID, tz, text: str, now: datetime) -> InboundResult:
        from app.services.task import TaskService

        parsed = parse_task_message(text, now.astimezone(tz))
        payload = TaskCreate(
            title=parsed.title,
            description=f"Criada pelo WhatsApp: “{text.strip()[:1000]}”",
            priority=TaskPriority(parsed.priority),
            due_at=parsed.due_local.astimezone(UTC) if parsed.due_local else None,
            due_has_time=parsed.due_has_time,
            assignee_id=user.id,
            recurrence=parsed.recurrence,
        )
        created = await TaskService(self.session, org_id, timezone_name=str(tz)).create_task(payload, actor_id=user.id)
        task = await self.session.get(Task, created.id)
        lines = [f"✅ Tarefa criada: *{parsed.title}*", f"📅 {_fmt_due(task, tz)}"]
        if parsed.corrected_year and task.due_at is not None:
            lines.append(f"_O ano {parsed.corrected_year} já passou, então usei {parsed.due_local.year}._")
        if parsed.recurrence:
            from app.domain.recurrence import describe

            lines.append(f"🔁 {describe(parsed.recurrence)}")
        if parsed.priority in PRIORITY_PT:
            lines.append(PRIORITY_PT[parsed.priority])
        if task.due_at is None:
            lines.append("_Dica: inclua uma data, ex.: “sexta às 10h”._")
        lines.append("Responda *desfazer* para apagar.")
        return InboundResult("\n".join(lines), "TASK", created.id)

    async def _undo(self, user: User, org_id: UUID, now: datetime) -> InboundResult:
        from app.services.task import TaskService

        last = await self.session.scalar(
            select(WhatsAppInboundMessage)
            .where(
                WhatsAppInboundMessage.user_id == user.id,
                WhatsAppInboundMessage.kind == "TASK",
                WhatsAppInboundMessage.task_id.is_not(None),
                WhatsAppInboundMessage.created_at >= now - UNDO_WINDOW,
            )
            .order_by(WhatsAppInboundMessage.created_at.desc())
            .limit(1)
        )
        if last is None or last.organization_id is None:
            return InboundResult("Não encontrei nenhuma tarefa recente criada por aqui.", "UNDO")
        task = await self.session.get(Task, last.task_id)
        if task is None:
            return InboundResult("Essa tarefa já tinha sido apagada.", "UNDO")
        title = task.title
        role = await self.session.scalar(
            select(Membership.role).where(
                Membership.user_id == user.id, Membership.organization_id == last.organization_id
            )
        )
        await TaskService(self.session, last.organization_id).delete_task(task.id, user.id, role or "MEMBER")
        last.kind = "TASK_UNDONE"
        return InboundResult(f"🗑️ Tarefa apagada: *{title}*", "UNDO")

    async def _today_tasks(self, user: User, org_id: UUID, tz, now: datetime) -> list[Task]:
        """Open tasks assigned to the user that are overdue or due today (stable order for "feito N")."""
        today = now.astimezone(tz).date()
        end = datetime.combine(today + timedelta(days=1), time(0), tzinfo=tz).astimezone(UTC)
        return list(
            (
                await self.session.execute(
                    select(Task)
                    .join(TaskAssignee, TaskAssignee.task_id == Task.id)
                    .where(
                        Task.organization_id == org_id,
                        TaskAssignee.user_id == user.id,
                        Task.due_at.is_not(None),
                        Task.due_at < end,
                        Task.status.not_in([TaskStatus.DONE.value, TaskStatus.CANCELLED.value]),
                    )
                    .order_by(Task.due_at.asc(), Task.id.asc())
                    .limit(30)
                )
            ).scalars().unique()
        )

    async def _complete(
        self, user: User, org_id: UUID, tz, now: datetime, number: int | None, quoted_id: str | None
    ) -> InboundResult:
        from app.models.notification import Notification, NotificationDelivery
        from app.schemas.task import TaskUpdate
        from app.services.task import TaskService

        task: Task | None = None
        if number is not None:
            items = await self._today_tasks(user, org_id, tz, now)
            if not 1 <= number <= len(items):
                return InboundResult(f"Não encontrei a tarefa {number}. Envie *hoje* para ver a lista numerada.", "DONE")
            task = items[number - 1]
        else:
            stmt = (
                select(Notification.entity_id)
                .join(NotificationDelivery, NotificationDelivery.notification_id == Notification.id)
                .where(
                    NotificationDelivery.channel == "WHATSAPP",
                    NotificationDelivery.status == "SENT",
                    Notification.user_id == user.id,
                    Notification.organization_id == org_id,
                    Notification.entity_type == "TASK",
                )
            )
            if quoted_id:
                stmt = stmt.where(NotificationDelivery.external_id == quoted_id[:128])
            else:
                stmt = stmt.where(NotificationDelivery.sent_at >= now - timedelta(hours=24))
            task_id = await self.session.scalar(stmt.order_by(NotificationDelivery.sent_at.desc()).limit(1))
            if task_id is None:
                return InboundResult(
                    "Não sei qual tarefa concluir. Responda *feito* em cima do lembrete, "
                    "ou envie *hoje* e depois *feito 1*, *feito 2*…",
                    "DONE",
                )
            task = await self.session.scalar(select(Task).where(Task.id == task_id, Task.organization_id == org_id))
        if task is None:
            return InboundResult("Essa tarefa não existe mais.", "DONE")
        if task.status == TaskStatus.DONE.value:
            return InboundResult(f"A tarefa *{task.title}* já estava concluída. 👍", "DONE")
        role = await self.session.scalar(
            select(Membership.role).where(Membership.user_id == user.id, Membership.organization_id == org_id)
        )
        await TaskService(self.session, org_id, timezone_name=str(tz)).update_task(
            task.id, TaskUpdate(status=TaskStatus.DONE), actor_id=user.id, actor_role=role or "MEMBER"
        )
        return InboundResult(f"✅ Concluída: *{task.title}*. Bom trabalho! 🎉", "DONE", task.id)

    async def _today(self, user: User, org_id: UUID, tz, now: datetime) -> InboundResult:
        today = now.astimezone(tz).date()
        tasks = await self._today_tasks(user, org_id, tz, now)
        if not tasks:
            return InboundResult("✅ Nada vencendo hoje nem atrasado. Bom trabalho!", "TODAY")
        number = {t.id: i for i, t in enumerate(tasks, start=1)}
        overdue, due_today = [], []
        for t in tasks:
            due = (t.due_at if t.due_at.tzinfo else t.due_at.replace(tzinfo=UTC)).astimezone(tz)
            (overdue if due.date() < today or (t.due_has_time and due < now) else due_today).append((t, due))
        lines = ["📋 *Suas tarefas*"]
        if overdue:
            lines.append(f"\n🔴 *Atrasadas ({len(overdue)})*")
            lines += [f"*{number[t.id]}.* {t.title} (venceu {d:%d/%m})" for t, d in overdue[:15]]
        if due_today:
            lines.append(f"\n🟠 *Hoje ({len(due_today)})*")
            lines += [
                f"*{number[t.id]}.* {t.title}" + (f" às {d:%H:%M}" if t.due_has_time else "") for t, d in due_today[:15]
            ]
        lines.append("\n_Responda *feito 1*, *feito 2*… para concluir._")
        lines.append(f"{self.frontend_url}/tasks")
        return InboundResult("\n".join(lines), "TODAY")
