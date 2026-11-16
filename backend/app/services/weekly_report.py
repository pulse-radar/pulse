"""Weekly management report: done, late, punctuality, per person and next week (e-mail + WhatsApp)."""

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from html import escape
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import TaskStatus
from app.integrations.email import EmailSender, OutgoingEmail
from app.integrations.whatsapp.base import WhatsAppGateway
from app.models.organization import Membership, Organization
from app.models.project import Project
from app.models.task import Task, TaskAssignee
from app.models.user import User
from app.models.weekly_report import WeeklyReportSettings
from app.models.whatsapp import WhatsAppGroupLink
from app.services.team_workload import TeamWorkloadService

logger = logging.getLogger("pulse.weekly_report")

WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
SHORT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
LIST_LIMIT = 10
ADMIN_ROLES = ("OWNER", "ADMIN")


class ReportSettingsIn(BaseModel):
    enabled: bool | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    hour: int | None = Field(default=None, ge=0, le=23)
    send_email: bool | None = None
    send_whatsapp: bool | None = None


class ReportSettingsOut(BaseModel):
    enabled: bool
    weekday: int
    hour: int
    send_email: bool
    send_whatsapp: bool
    last_sent_on: date | None = None
    recipients: list[str] = Field(default_factory=list)


@dataclass
class Line:
    title: str
    owner: str | None
    project: str | None
    when: datetime | None
    on_time: bool | None = None


@dataclass
class WeeklyReport:
    org_name: str
    start: date
    end: date
    done: list[Line] = field(default_factory=list)
    overdue: list[Line] = field(default_factory=list)
    next_week: list[Line] = field(default_factory=list)
    created: int = 0
    punctuality: int | None = None
    people: list[dict] = field(default_factory=list)


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def build_report(session: AsyncSession, organization_id: UUID, now: datetime | None = None) -> WeeklyReport:
    now = _utc(now or datetime.now(UTC))
    org = await session.get(Organization, organization_id)
    tz = resolve_zoneinfo(org.default_timezone if org else "America/Sao_Paulo")
    local_today = now.astimezone(tz).date()
    week_ago = now - timedelta(days=7)
    next_end = now + timedelta(days=8)

    tasks = list(
        (
            await session.execute(
                select(Task).where(
                    Task.organization_id == organization_id,
                    Task.status != TaskStatus.CANCELLED.value,
                    (
                        (Task.status == TaskStatus.DONE.value) & (Task.completed_at >= week_ago)
                        | (Task.status != TaskStatus.DONE.value)
                    ),
                )
            )
        ).scalars()
    )
    ids = [t.id for t in tasks] or [UUID(int=0)]
    owners = dict(
        (
            await session.execute(
                select(TaskAssignee.task_id, User.full_name)
                .join(User, User.id == TaskAssignee.user_id)
                .where(TaskAssignee.task_id.in_(ids), TaskAssignee.role == "PRIMARY")
            )
        ).all()
    )
    project_ids = {t.project_id for t in tasks if t.project_id}
    projects = (
        dict((await session.execute(select(Project.id, Project.name).where(Project.id.in_(project_ids)))).all())
        if project_ids
        else {}
    )

    report = WeeklyReport(org_name=org.name if org else "", start=(now - timedelta(days=6)).astimezone(tz).date(), end=local_today)
    measured = on_time = 0
    for t in tasks:
        line = Line(t.title, owners.get(t.id), projects.get(t.project_id), None)
        due = _utc(t.due_at) if t.due_at else None
        if t.status == TaskStatus.DONE.value:
            done_at = _utc(t.completed_at) if t.completed_at else None
            line.when = done_at
            if due and done_at:
                ok = done_at <= due if t.due_has_time else done_at.astimezone(tz).date() <= due.astimezone(tz).date()
                line.on_time = ok
                measured += 1
                on_time += int(ok)
            report.done.append(line)
            continue
        if due is None:
            continue
        line.when = due
        late = due < now if t.due_has_time else due.astimezone(tz).date() < local_today
        if late:
            report.overdue.append(line)
        elif due <= next_end:
            report.next_week.append(line)
    report.done.sort(key=lambda x: x.when or now, reverse=True)
    report.overdue.sort(key=lambda x: x.when or now)
    report.next_week.sort(key=lambda x: x.when or now)
    report.punctuality = round(100 * on_time / measured) if measured else None
    report.created = int(
        await session.scalar(
            select(func.count(Task.id)).where(Task.organization_id == organization_id, Task.created_at >= week_ago)
        )
        or 0
    )
    workload = await TeamWorkloadService(session, organization_id).compute(now=now)
    report.people = [
        {"name": p.full_name, "done": p.done_7d, "overdue": p.overdue, "open": p.open}
        for p in workload.people
        if p.user_id is not None and (p.done_7d or p.overdue or p.open)
    ]
    return report


def _fmt_day(d: datetime | None, tz) -> str:
    if d is None:
        return ""
    local = d.astimezone(tz)
    return f"{SHORT[local.weekday()]} {local:%d/%m}"


def render_email(report: WeeklyReport, frontend_url: str, tz) -> tuple[str, str, str]:
    period = f"{report.start:%d/%m} a {report.end:%d/%m}"
    subject = f"PULSE · Relatório semanal ({period}) — {report.org_name}"
    punct = f"{report.punctuality}%" if report.punctuality is not None else "—"

    def rows(lines: list[Line], kind: str) -> str:
        if not lines:
            return '<p style="margin:6px 0 0;color:#64748b;font-size:14px">Nada por aqui.</p>'
        out = []
        for ln in lines[:LIST_LIMIT]:
            meta = " · ".join(escape(x) for x in (ln.owner or "sem responsável", ln.project or "") if x)
            badge = ""
            if kind == "done" and ln.on_time is False:
                badge = ' <span style="color:#fca5a5">(com atraso)</span>'
            out.append(
                f'<tr><td style="padding:7px 0;border-bottom:1px solid #1e2a44;font-size:14px;color:#e2e8f0">{escape(ln.title)}{badge}'
                f'<br><span style="font-size:12px;color:#64748b">{meta}</span></td>'
                f'<td style="padding:7px 0;border-bottom:1px solid #1e2a44;font-size:12px;color:#94a3b8;text-align:right;white-space:nowrap">{_fmt_day(ln.when, tz)}</td></tr>'
            )
        more = len(lines) - LIST_LIMIT
        tail = f'<p style="margin:6px 0 0;color:#64748b;font-size:12px">… e mais {more}</p>' if more > 0 else ""
        return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(out)}</table>{tail}'

    people = "".join(
        f'<tr><td style="padding:6px 0;font-size:14px;color:#e2e8f0">{escape(p["name"])}</td>'
        f'<td style="padding:6px 0;font-size:13px;color:#86efac;text-align:right">{p["done"]} entregues</td>'
        f'<td style="padding:6px 0 6px 12px;font-size:13px;color:{"#fca5a5" if p["overdue"] else "#64748b"};text-align:right">{p["overdue"]} atrasadas</td></tr>'
        for p in sorted(report.people, key=lambda p: (-p["done"], p["overdue"]))[:15]
    ) or '<tr><td style="color:#64748b;font-size:14px">Sem movimentação.</td></tr>'

    def kpi(label: str, value: str, color: str) -> str:
        return (
            f'<td style="padding:12px;background:#111a2e;border-radius:12px;text-align:center">'
            f'<div style="font-size:24px;font-weight:700;color:{color}">{value}</div>'
            f'<div style="font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#64748b">{label}</div></td>'
        )

    spacer = '<td style="width:8px"></td>'
    section = '<h2 style="margin:26px 0 4px;font-size:16px;color:#ffffff">{}</h2>'
    html = f"""<!doctype html>
<html lang="pt-BR"><body style="margin:0;background:#06080f;font-family:Inter,Segoe UI,Arial,sans-serif;color:#e2e8f0">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:28px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;background:#0d1220;border:1px solid #1e2a44;border-radius:18px;padding:30px">
<tr><td>
<p style="margin:0;font-size:13px;letter-spacing:.3em;font-weight:700;color:#22d3ee">PULSE</p>
<h1 style="margin:12px 0 2px;font-size:22px;color:#ffffff">Relatório semanal</h1>
<p style="margin:0 0 18px;font-size:14px;color:#94a3b8">{escape(report.org_name)} · {period}</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
{kpi("Concluídas", str(len(report.done)), "#86efac")}{spacer}{kpi("Atrasadas", str(len(report.overdue)), "#fca5a5")}{spacer}{kpi("Criadas", str(report.created), "#a5b4fc")}{spacer}{kpi("Pontualidade", punct, "#67e8f9")}
</tr></table>
{section.format("✅ Concluídas na semana")}{rows(report.done, "done")}
{section.format("🔴 Atrasadas agora")}{rows(report.overdue, "overdue")}
{section.format("📅 Vencem nos próximos 7 dias")}{rows(report.next_week, "next")}
{section.format("👥 Por pessoa")}<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{people}</table>
<p style="margin:28px 0 0"><a href="{escape(frontend_url.rstrip('/'), quote=True)}/manager" style="display:inline-block;background:#6366f1;color:#ffffff;text-decoration:none;font-weight:600;padding:12px 22px;border-radius:12px">Abrir o Painel do gestor</a></p>
<p style="margin:18px 0 0;font-size:12px;color:#64748b">Você recebe este resumo como dono/administrador. Ajuste dia, horário e canais em Configurações.</p>
</td></tr></table></td></tr></table></body></html>"""

    def text_list(lines: list[Line]) -> str:
        if not lines:
            return "  Nada por aqui."
        body = [f"  • {ln.title} — {ln.owner or 'sem responsável'} ({_fmt_day(ln.when, tz)})" for ln in lines[:LIST_LIMIT]]
        if len(lines) > LIST_LIMIT:
            body.append(f"  … e mais {len(lines) - LIST_LIMIT}")
        return "\n".join(body)

    text = (
        f"PULSE · Relatório semanal — {report.org_name} ({period})\n\n"
        f"Concluídas: {len(report.done)} · Atrasadas: {len(report.overdue)} · Criadas: {report.created} · Pontualidade: {punct}\n\n"
        f"CONCLUÍDAS NA SEMANA\n{text_list(report.done)}\n\nATRASADAS AGORA\n{text_list(report.overdue)}\n\n"
        f"VENCEM NOS PRÓXIMOS 7 DIAS\n{text_list(report.next_week)}\n\n{frontend_url.rstrip('/')}/manager"
    )
    return subject, html, text


def render_whatsapp(report: WeeklyReport, frontend_url: str, tz) -> str:
    punct = f"{report.punctuality}%" if report.punctuality is not None else "—"
    lines = [
        f"📊 *PULSE — Relatório semanal*\n{report.org_name} · {report.start:%d/%m} a {report.end:%d/%m}",
        f"✅ {len(report.done)} concluídas · 🔴 {len(report.overdue)} atrasadas · 🆕 {report.created} criadas · ⏱️ {punct} no prazo",
    ]
    top = sorted(report.people, key=lambda p: -p["done"])[:3]
    if top and top[0]["done"]:
        lines.append("🏆 *Mais entregas:* " + ", ".join(f"{p['name'].split()[0]} ({p['done']})" for p in top if p["done"]))
    late = [p for p in sorted(report.people, key=lambda p: -p["overdue"]) if p["overdue"]][:3]
    if late:
        lines.append("⚠️ *Com atrasos:* " + ", ".join(f"{p['name'].split()[0]} ({p['overdue']})" for p in late))
    if report.next_week:
        lines.append(
            "📅 *Próxima semana:*\n"
            + "\n".join(f"• {ln.title} ({_fmt_day(ln.when, tz)})" for ln in report.next_week[:6])
            + (f"\n… e mais {len(report.next_week) - 6}" if len(report.next_week) > 6 else "")
        )
    lines.append(f"{frontend_url.rstrip('/')}/manager")
    return "\n\n".join(lines)


async def _settings_row(session: AsyncSession, organization_id: UUID) -> WeeklyReportSettings:
    row = await session.scalar(select(WeeklyReportSettings).where(WeeklyReportSettings.organization_id == organization_id))
    if row is None:
        row = WeeklyReportSettings(organization_id=organization_id, enabled=True, weekday=4, hour=17, send_email=True, send_whatsapp=False)
        session.add(row)
        await session.flush()
    return row


async def admin_emails(session: AsyncSession, organization_id: UUID) -> list[str]:
    rows = await session.execute(
        select(User.email)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.organization_id == organization_id,
            Membership.is_active.is_(True),
            Membership.role.in_(ADMIN_ROLES),
            User.is_active.is_(True),
        )
    )
    return sorted({r[0] for r in rows})


async def get_settings_out(session: AsyncSession, organization_id: UUID) -> ReportSettingsOut:
    row = await _settings_row(session, organization_id)
    return ReportSettingsOut(
        enabled=row.enabled,
        weekday=row.weekday,
        hour=row.hour,
        send_email=row.send_email,
        send_whatsapp=row.send_whatsapp,
        last_sent_on=row.last_sent_on,
        recipients=await admin_emails(session, organization_id),
    )


async def update_settings(session: AsyncSession, organization_id: UUID, data: ReportSettingsIn) -> ReportSettingsOut:
    row = await _settings_row(session, organization_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(row, k, v)
    await session.flush()
    return await get_settings_out(session, organization_id)


async def send_report(
    session: AsyncSession,
    organization_id: UUID,
    *,
    email_sender: EmailSender | None,
    gateway: WhatsAppGateway | None,
    send_email: bool,
    send_whatsapp: bool,
    now: datetime | None = None,
    skip_if_empty: bool = False,
) -> dict[str, int]:
    frontend_url = get_settings().frontend_url
    org = await session.get(Organization, organization_id)
    tz = resolve_zoneinfo(org.default_timezone if org else "America/Sao_Paulo")
    report = await build_report(session, organization_id, now)
    stats = {"emails": 0, "whatsapp": 0}
    if skip_if_empty and not (report.done or report.overdue or report.next_week or report.created):
        return stats  # unused workspace: do not send an empty report
    if send_email and email_sender is not None:
        subject, html, text = render_email(report, frontend_url, tz)
        for to in await admin_emails(session, organization_id):
            try:
                await email_sender.send(OutgoingEmail(to=to, subject=subject, html=html, text=text))
                stats["emails"] += 1
            except Exception:  # noqa: BLE001 — one bad address must not stop the others
                logger.exception("Weekly report e-mail failed")
    if send_whatsapp and gateway is not None and gateway.status().can_send:
        msg = render_whatsapp(report, frontend_url, tz)
        group = await session.scalar(
            select(WhatsAppGroupLink.group_jid).where(
                WhatsAppGroupLink.organization_id == organization_id,
                WhatsAppGroupLink.target_type == "ORGANIZATION",
                WhatsAppGroupLink.enabled.is_(True),
            )
        )
        targets = [group] if group else [
            r[0]
            for r in await session.execute(
                select(User.whatsapp_phone)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    Membership.organization_id == organization_id,
                    Membership.role.in_(ADMIN_ROLES),
                    Membership.is_active.is_(True),
                    User.whatsapp_phone.is_not(None),
                    User.whatsapp_verified_at.is_not(None),
                )
            )
        ]
        for target in targets:
            if (await gateway.send_text(target, msg)).success:
                stats["whatsapp"] += 1
    return stats


async def process_weekly_reports(
    session: AsyncSession,
    *,
    email_sender: EmailSender | None,
    gateway: WhatsAppGateway | None,
    now: datetime | None = None,
    limit: int = 3,
) -> dict[str, int]:
    """Send each workspace's report once, on its weekday at/after its hour (local time)."""
    now = _utc(now or datetime.now(UTC))
    totals = {"reports": 0, "emails": 0, "whatsapp": 0}
    orgs = (
        await session.execute(
            select(Organization.id, Organization.default_timezone).where(Organization.is_active.is_(True))
        )
    ).all()
    for org_id, tz_name in orgs:
        if totals["reports"] >= limit:
            break
        local = now.astimezone(resolve_zoneinfo(tz_name or "America/Sao_Paulo"))
        row = await session.scalar(select(WeeklyReportSettings).where(WeeklyReportSettings.organization_id == org_id))
        enabled, weekday, hour = (row.enabled, row.weekday, row.hour) if row else (True, 4, 17)
        if not enabled or local.weekday() != weekday or local.hour < hour:
            continue
        if row is not None and row.last_sent_on == local.date():
            continue
        row = row or await _settings_row(session, org_id)
        row.last_sent_on = local.date()
        await session.flush()
        stats = await send_report(
            session,
            org_id,
            email_sender=email_sender,
            gateway=gateway,
            send_email=row.send_email,
            send_whatsapp=row.send_whatsapp,
            now=now,
            skip_if_empty=True,
        )
        totals["reports"] += 1
        totals["emails"] += stats["emails"]
        totals["whatsapp"] += stats["whatsapp"]
    return totals
