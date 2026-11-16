"""Private calendar link (ICS): your PULSE deadlines inside Google Agenda, Outlook or iPhone.

The person generates a secret link; the calendar app re-reads it every few hours. Only a hash
of the secret is stored; generating a new link stops the old one.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import DEFAULT_TIMEZONE, resolve_zoneinfo
from app.domain.enums import TaskStatus
from app.models.organization import Membership, Organization
from app.models.project import Project
from app.models.task import Task, TaskAssignee
from app.models.user import User

MAX_EVENTS = 1000
DONE_WINDOW = timedelta(days=14)
PRIORITY_PT = {"URGENT": "Urgente", "HIGH": "Alta", "MEDIUM": "Média", "LOW": "Baixa"}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def feed_url(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/api/v1/calendar/feed/{token}.ics"


async def create_link(session: AsyncSession, membership: Membership) -> str:
    token = secrets.token_urlsafe(32)
    membership.calendar_token_hash = _hash(token)
    membership.calendar_token_created_at = datetime.now(UTC)
    await session.flush()
    return token


async def revoke_link(session: AsyncSession, membership: Membership) -> None:
    membership.calendar_token_hash = None
    membership.calendar_token_created_at = None
    await session.flush()


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line: str) -> str:
    """RFC 5545: lines up to 75 octets, continuation lines start with a space."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, current = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(current) + len(b) > (75 if not parts else 74):
            parts.append(current.decode("utf-8"))
            current = b""
        current += b
    parts.append(current.decode("utf-8"))
    return "\r\n ".join(parts)


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def build_feed(session: AsyncSession, token: str, base_url: str) -> str | None:
    """The .ics text for the token, or None when the link does not exist (anymore)."""
    row = (
        await session.execute(
            select(Membership, User, Organization)
            .join(User, User.id == Membership.user_id)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.calendar_token_hash == _hash(token), Membership.is_active.is_(True))
        )
    ).first()
    if row is None:
        return None
    membership, user, org = row
    if not user.is_active or not org.is_active:
        return None
    tz = resolve_zoneinfo(getattr(org, "default_timezone", None) or user.timezone or DEFAULT_TIMEZONE)
    now = datetime.now(UTC)
    tasks = (
        await session.execute(
            select(Task, Project.name)
            .join(TaskAssignee, TaskAssignee.task_id == Task.id)
            .outerjoin(Project, Project.id == Task.project_id)
            .where(
                Task.organization_id == org.id,
                TaskAssignee.user_id == user.id,
                Task.due_at.is_not(None),
                Task.status != TaskStatus.CANCELLED.value,
            )
            .order_by(Task.due_at.desc())
            .limit(MAX_EVENTS)
        )
    ).all()

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//PULSE//Prazos//PT-BR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(f'PULSE · {org.name}')}",
        f"X-WR-TIMEZONE:{tz.key}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT2H",
        "X-PUBLISHED-TTL:PT2H",
    ]
    seen: set[UUID] = set()
    for task, project_name in tasks:
        if task.id in seen:
            continue
        seen.add(task.id)
        done = task.status == TaskStatus.DONE.value
        if done and (task.completed_at is None or now - _utc(task.completed_at) > DONE_WINDOW):
            continue
        due = _utc(task.due_at)
        summary = ("✅ " if done else "") + task.title
        details = [f"Prioridade: {PRIORITY_PT.get(task.priority, task.priority)}"]
        if project_name:
            details.append(f"Projeto: {project_name}")
        if task.approval_status == "PENDING":
            details.append("Aguardando aprovação do gestor")
        url = f"{base_url.rstrip('/')}/tasks?task={task.id}"
        details.append(url)
        lines += ["BEGIN:VEVENT", f"UID:{task.id}@pulse", f"DTSTAMP:{_utc(task.updated_at).strftime('%Y%m%dT%H%M%SZ')}"]
        if task.due_has_time:
            lines += [f"DTSTART:{due.strftime('%Y%m%dT%H%M%SZ')}", "DURATION:PT30M"]
        else:
            day = due.astimezone(tz).date()
            lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
        lines += [
            f"SUMMARY:{_escape(summary)}",
            f"DESCRIPTION:{_escape(chr(10).join(details))}",
            f"URL:{url}",
            f"STATUS:{'CONFIRMED'}",
            "TRANSP:TRANSPARENT",
        ]
        if not done:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_escape(task.title)}", "TRIGGER:-PT1H" if task.due_has_time else "TRIGGER:PT9H", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
