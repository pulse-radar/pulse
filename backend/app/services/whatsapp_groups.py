"""WhatsApp groups linked to a team or project: daily digest of deadlines."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, PulseError
from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import TaskStatus
from app.integrations.whatsapp.base import WhatsAppGateway, WhatsAppGroupError
from app.models.organization import Organization
from app.models.project import Project
from app.models.task import Task, TaskAssignee
from app.models.team import Team, TeamMember
from app.models.user import User
from app.models.whatsapp import WhatsAppGroupLink

logger = logging.getLogger("pulse.whatsapp.groups")

TARGET_TYPES = ("TEAM", "PROJECT", "ORGANIZATION")  # ORGANIZATION = whole workspace (e.g. managers)
UPCOMING_DAYS = 7
# Same horizons as the reminders: tomorrow, up to 3, up to 5 and up to 7 days ahead.
HORIZONS: list[tuple[str, str, str, int, int]] = [
    ("d1", "🟡", "Amanhã", 1, 1),
    ("d3", "🔵", "Em até 3 dias", 2, 3),
    ("d5", "🟣", "Em até 5 dias", 4, 5),
    ("d7", "⚪", "Em até 7 dias", 6, 7),
]
MAX_PER_SECTION = 8
MAX_PER_SECTION_GENERAL = 15
WEEKDAYS_PT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


@dataclass
class DigestItem:
    title: str
    owner: str | None
    due_local: datetime
    has_time: bool
    context: str | None = None  # team/project name in the general digest


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def _target_name(session: AsyncSession, organization_id: UUID, target_type: str, target_id: UUID) -> str | None:
    if target_type == "ORGANIZATION":
        if target_id != organization_id:
            return None
        return await session.scalar(select(Organization.name).where(Organization.id == organization_id))
    model = Team if target_type == "TEAM" else Project
    return await session.scalar(
        select(model.name).where(model.id == target_id, model.organization_id == organization_id)
    )


async def collect_digest(session: AsyncSession, link: WhatsAppGroupLink, now: datetime) -> dict[str, list[DigestItem]]:
    tz = resolve_zoneinfo(link.timezone)
    now_local = _utc(now).astimezone(tz)
    today = now_local.date()
    horizon_end = datetime.combine(today + timedelta(days=UPCOMING_DAYS + 1), time(0), tzinfo=tz)

    stmt = select(Task).where(
        Task.organization_id == link.organization_id,
        Task.due_at.is_not(None),
        Task.due_at < horizon_end.astimezone(UTC),
        Task.status.not_in([TaskStatus.DONE.value, TaskStatus.CANCELLED.value]),
    )
    if link.target_type == "PROJECT":
        stmt = stmt.where(Task.project_id == link.target_id)
    elif link.target_type == "ORGANIZATION":
        pass  # every task of the workspace
    else:
        members = select(TeamMember.user_id).where(
            TeamMember.team_id == link.target_id, TeamMember.organization_id == link.organization_id
        )
        assigned = select(TaskAssignee.task_id).where(
            TaskAssignee.organization_id == link.organization_id, TaskAssignee.user_id.in_(members)
        )
        stmt = stmt.where(or_(Task.team_id == link.target_id, Task.id.in_(assigned)))
    tasks = list((await session.execute(stmt.order_by(Task.due_at.asc()).limit(200))).scalars())

    owners: dict[UUID, str] = {}
    if tasks:
        rows = await session.execute(
            select(TaskAssignee.task_id, User.full_name)
            .join(User, User.id == TaskAssignee.user_id)
            .where(TaskAssignee.task_id.in_([t.id for t in tasks]), TaskAssignee.role == "PRIMARY")
        )
        owners = {task_id: name for task_id, name in rows.all()}

    contexts: dict[UUID, str] = {}
    if tasks and link.target_type == "ORGANIZATION":
        team_ids = {t.team_id for t in tasks if t.team_id}
        project_ids = {t.project_id for t in tasks if t.project_id}
        teams = dict((await session.execute(select(Team.id, Team.name).where(Team.id.in_(team_ids)))).all()) if team_ids else {}
        projects = (
            dict((await session.execute(select(Project.id, Project.name).where(Project.id.in_(project_ids)))).all())
            if project_ids
            else {}
        )
        for t in tasks:
            name = teams.get(t.team_id) or projects.get(t.project_id)
            if name:
                contexts[t.id] = name

    out: dict[str, list[DigestItem]] = {"overdue": [], "today": [], **{key: [] for key, *_ in HORIZONS}}
    for t in tasks:
        due_local = _utc(t.due_at).astimezone(tz)
        item = DigestItem(t.title, owners.get(t.id), due_local, bool(t.due_has_time), contexts.get(t.id))
        overdue = (_utc(t.due_at) < _utc(now)) if t.due_has_time else (due_local.date() < today)
        if overdue:
            out["overdue"].append(item)
        elif due_local.date() == today:
            out["today"].append(item)
        else:
            days = (due_local.date() - today).days
            for key, _emoji, _title, lo, hi in HORIZONS:
                if lo <= days <= hi:
                    out[key].append(item)
                    break
    return out


def _first_name(name: str | None) -> str:
    return name.split()[0] if name else "sem responsável"


def format_digest(
    target_label: str,
    sections: dict[str, list[DigestItem]],
    now_local: datetime,
    link_url: str,
    max_per_section: int = MAX_PER_SECTION,
) -> str:
    header = f"📋 *PULSE — {target_label}*\n{WEEKDAYS_PT[now_local.weekday()]}, {now_local:%d/%m}"
    blocks: list[str] = []

    def section(emoji: str, title: str, items: list[DigestItem], fmt) -> None:
        if not items:
            return
        lines = [f"{emoji} *{title} ({len(items)})*"]
        lines += [f"• {fmt(i)}" + (f" · _{i.context}_" if i.context else "") for i in items[:max_per_section]]
        if len(items) > max_per_section:
            lines.append(f"  … e mais {len(items) - max_per_section}")
        blocks.append("\n".join(lines))

    section("🔴", "Atrasadas", sections["overdue"], lambda i: f"{i.title} — {_first_name(i.owner)} (venceu {i.due_local:%d/%m})")
    section(
        "🟠",
        "Vencem hoje",
        sections["today"],
        lambda i: f"{i.title} — {_first_name(i.owner)}" + (f" até {i.due_local:%H:%M}" if i.has_time else ""),
    )
    for key, emoji, title, _lo, _hi in HORIZONS:
        section(
            emoji,
            title,
            sections.get(key, []),
            lambda i: f"{i.title} — {_first_name(i.owner)} ({WEEKDAYS_PT[i.due_local.weekday()]} {i.due_local:%d/%m}"
            + (f" {i.due_local:%H:%M})" if i.has_time else ")"),
        )
    if not blocks:
        blocks.append("✅ Tudo em dia: nada atrasado nem vencendo nos próximos dias.")
    return "\n\n".join([header, *blocks, link_url])


async def build_digest_text(session: AsyncSession, link: WhatsAppGroupLink, now: datetime, frontend_url: str) -> str | None:
    name = await _target_name(session, link.organization_id, link.target_type, link.target_id)
    if name is None:
        return None
    label = {"TEAM": f"Time {name}", "PROJECT": f"Projeto {name}", "ORGANIZATION": f"Visão geral · {name}"}[
        link.target_type
    ]
    sections = await collect_digest(session, link, now)
    path = f"/projects/{link.target_id}" if link.target_type == "PROJECT" else "/tasks"
    tz = resolve_zoneinfo(link.timezone)
    limit = MAX_PER_SECTION_GENERAL if link.target_type == "ORGANIZATION" else MAX_PER_SECTION
    return format_digest(label, sections, _utc(now).astimezone(tz), f"{frontend_url.rstrip('/')}{path}", limit)


def digest_due(link: WhatsAppGroupLink, now: datetime) -> bool:
    now_local = _utc(now).astimezone(resolve_zoneinfo(link.timezone))
    if link.weekdays_only and now_local.weekday() >= 5:
        return False
    if link.last_digest_on == now_local.date():
        return False
    return (now_local.hour, now_local.minute) >= (link.digest_hour, link.digest_minute)


async def process_group_digests(
    session: AsyncSession,
    gateway: WhatsAppGateway | None,
    *,
    frontend_url: str,
    now: datetime | None = None,
    limit: int = 5,
) -> dict[str, int]:
    """Send today's digest to every linked group whose time has come (once per day)."""
    now = now or datetime.now(UTC)
    stats = {"sent": 0, "failed": 0}
    if gateway is None or not gateway.status().can_send:
        return stats
    stmt = select(WhatsAppGroupLink).where(WhatsAppGroupLink.enabled.is_(True))
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    links = [lk for lk in (await session.execute(stmt)).scalars() if digest_due(lk, now)][:limit]
    for link in links:
        today = _utc(now).astimezone(resolve_zoneinfo(link.timezone)).date()
        text = await build_digest_text(session, link, now, frontend_url)
        if text is None:  # team/project deleted
            link.enabled = False
            link.last_error = "Time/projeto não existe mais."
            continue
        result = await gateway.send_text(link.group_jid, text)
        if result.success:
            link.last_digest_on = today
            link.last_error = None
            stats["sent"] += 1
        else:
            link.last_error = (result.error or "Falha no envio")[:500]
            if not result.retryable:
                link.last_digest_on = today
            stats["failed"] += 1
    await session.flush()
    return stats


class WhatsAppGroupService:
    def __init__(self, session: AsyncSession, organization_id: UUID, gateway: WhatsAppGateway | None) -> None:
        self.session = session
        self.organization_id = organization_id
        self.gateway = gateway

    async def _get(self, link_id: UUID) -> WhatsAppGroupLink:
        link = await self.session.scalar(
            select(WhatsAppGroupLink).where(
                WhatsAppGroupLink.id == link_id, WhatsAppGroupLink.organization_id == self.organization_id
            )
        )
        if link is None:
            raise NotFoundError(code="WHATSAPP_GROUP_NOT_FOUND", message="Grupo não encontrado.")
        return link

    async def list(self) -> list[tuple[WhatsAppGroupLink, str | None]]:
        links = list(
            (
                await self.session.execute(
                    select(WhatsAppGroupLink)
                    .where(WhatsAppGroupLink.organization_id == self.organization_id)
                    .order_by(WhatsAppGroupLink.created_at.asc())
                )
            ).scalars()
        )
        return [
            (lk, await _target_name(self.session, self.organization_id, lk.target_type, lk.target_id)) for lk in links
        ]

    async def create(
        self,
        *,
        target_type: str,
        target_id: UUID | None,
        invite_link: str,
        digest_hour: int,
        digest_minute: int,
        weekdays_only: bool,
        actor_id: UUID,
    ) -> WhatsAppGroupLink:
        if target_type not in TARGET_TYPES:
            raise PulseError(code="INVALID_TARGET", message="Tipo inválido.", status_code=422)
        if target_type == "ORGANIZATION":
            target_id = self.organization_id
        if target_id is None:
            raise PulseError(code="INVALID_TARGET", message="Escolha o time ou projeto.", status_code=422)
        if await _target_name(self.session, self.organization_id, target_type, target_id) is None:
            raise NotFoundError(code="TARGET_NOT_FOUND", message="Time ou projeto não encontrado.")
        exists = await self.session.scalar(
            select(WhatsAppGroupLink.id).where(
                WhatsAppGroupLink.organization_id == self.organization_id,
                WhatsAppGroupLink.target_type == target_type,
                WhatsAppGroupLink.target_id == target_id,
            )
        )
        if exists:
            raise ConflictError(
                code="WHATSAPP_GROUP_EXISTS",
                message="Já existe um grupo geral." if target_type == "ORGANIZATION" else "Este item já tem um grupo ligado.",
            )
        if self.gateway is None or not self.gateway.status().can_send:
            raise PulseError(
                code="WHATSAPP_UNAVAILABLE", message="O WhatsApp do PULSE não está conectado.", status_code=503
            )
        try:
            group = await self.gateway.join_group(invite_link)
        except WhatsAppGroupError as exc:
            raise PulseError(code="WHATSAPP_GROUP_JOIN_FAILED", message=str(exc), status_code=422) from exc

        tz = await self.session.scalar(
            select(Organization.default_timezone).where(Organization.id == self.organization_id)
        )
        link = WhatsAppGroupLink(
            organization_id=self.organization_id,
            target_type=target_type,
            target_id=target_id,
            group_jid=group.jid,
            group_name=group.name,
            enabled=True,
            digest_hour=digest_hour,
            digest_minute=digest_minute,
            weekdays_only=weekdays_only,
            timezone=tz or "America/Sao_Paulo",
            created_by=actor_id,
        )
        self.session.add(link)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError(code="WHATSAPP_GROUP_EXISTS", message="Este item já tem um grupo ligado.") from exc
        return link

    async def update(self, link_id: UUID, data: dict) -> WhatsAppGroupLink:
        link = await self._get(link_id)
        for field in ("enabled", "digest_hour", "digest_minute", "weekdays_only"):
            if field in data and data[field] is not None:
                setattr(link, field, data[field])
        if {"digest_hour", "digest_minute"} & data.keys():
            link.last_digest_on = None  # new time applies today if it has not passed yet
        await self.session.flush()
        return link

    async def delete(self, link_id: UUID, *, leave_group: bool) -> None:
        link = await self._get(link_id)
        jid = link.group_jid
        await self.session.delete(link)
        await self.session.flush()
        still_used = await self.session.scalar(select(WhatsAppGroupLink.id).where(WhatsAppGroupLink.group_jid == jid))
        if leave_group and not still_used and self.gateway is not None:
            await self.gateway.leave_group(jid)

    async def send_now(self, link_id: UUID, frontend_url: str) -> None:
        link = await self._get(link_id)
        if self.gateway is None or not self.gateway.status().can_send:
            raise PulseError(
                code="WHATSAPP_UNAVAILABLE", message="O WhatsApp do PULSE não está conectado.", status_code=503
            )
        text = await build_digest_text(self.session, link, datetime.now(UTC), frontend_url)
        if text is None:
            raise NotFoundError(code="TARGET_NOT_FOUND", message="Time ou projeto não encontrado.")
        result = await self.gateway.send_text(link.group_jid, text)
        if not result.success:
            raise PulseError(code="WHATSAPP_SEND_FAILED", message=result.error or "Falha no envio.", status_code=502)
