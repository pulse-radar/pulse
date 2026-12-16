"""From captured content to PULSE tasks.

Free text (e-mail, Drive document, meeting notes) goes through the existing Smart Import:
an `ImportJob` is queued, the import worker interprets it (local heuristics or the optional
AI with its no-invention guard), then `after_analysis()` either confirms it automatically
(mode AUTO) or leaves it in "Importar tarefas" and notifies the person (mode REVIEW).

Calendar events are already structured: they become one task each, kept in sync with the event.
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import PulseError
from app.domain.deadline import TaskDeadlineService, resolve_zoneinfo
from app.domain.enums import (
    DuplicateDecision,
    ImportSourceType,
    ImportStatus,
    NotificationType,
    TaskStatus,
)
from app.models.capture import CaptureConnection, CaptureEvent
from app.models.imports import ImportItem, ImportJob
from app.models.organization import Membership, Organization
from app.models.task import Task
from app.models.user import User
from app.schemas.imports import ImportItemData
from app.schemas.task import TaskCreate, TaskUpdate

logger = logging.getLogger("pulse.capture")

SOURCE_LABEL = {"GMAIL": "Gmail", "DRIVE": "Google Drive", "MEETING": "Reunião", "CALENDAR": "Google Agenda"}
_BULLET = re.compile(r"^\s*(?:[-•*▪◦]|\d+[.)]|\[[ xX]?\])\s+")
_GEMINI_OWNER = re.compile(r"^\s*(?:[-•*]\s*)?\[(?P<who>[^\]]{2,60})\]\s*(?P<rest>.+)$")


@dataclass
class Workspace:
    organization_id: UUID
    user: User
    role: str
    timezone: str


async def workspace_of(session: AsyncSession, conn: CaptureConnection) -> Workspace | None:
    row = (
        await session.execute(
            select(User, Membership.role, Organization.default_timezone)
            .join(Membership, Membership.user_id == User.id)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(
                User.id == conn.user_id,
                Membership.organization_id == conn.organization_id,
                Membership.is_active.is_(True),
                User.is_active.is_(True),
                Organization.is_active.is_(True),
            )
        )
    ).first()
    if row is None or row[1] == "VIEWER":
        return None
    user, role, org_tz = row
    return Workspace(conn.organization_id, user, role, org_tz or user.timezone or "America/Sao_Paulo")


def as_bullets(text: str) -> str:
    """Each line of an action-item section is one task ("[Ana] enviar..." keeps Ana as owner)."""
    out: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        m = _GEMINI_OWNER.match(line)
        if m:
            out.append(f"- {m.group('rest').strip()} (responsável: {m.group('who').strip()})")
        elif _BULLET.match(line):
            out.append(line.rstrip())
        else:
            out.append(f"- {line.strip()}")
    return "\n".join(out)


def gmail_import_text(fields: dict[str, str], ai_active: bool) -> str:
    """With AI, the whole e-mail is read. Locally, the subject is THE task and the body's lists
    become its checklist: prose sentences ("Segue o arquivo...") never turn into extra tasks."""
    if ai_active:
        return f"Assunto: {fields['subject']}\n\n{fields['body']}".strip()
    lines = [f"- {fields['subject']}"]
    for line in fields["body"].splitlines():
        if _BULLET.match(line):
            lines.append("    " + line.strip())
    return "\n".join(lines)


def fingerprint(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


async def _event(session: AsyncSession, conn: CaptureConnection, source: str, external_id: str) -> CaptureEvent | None:
    return await session.scalar(
        select(CaptureEvent).where(
            CaptureEvent.connection_id == conn.id,
            CaptureEvent.source == source,
            CaptureEvent.external_id == external_id[:255],
        )
    )


async def queue_text(
    session: AsyncSession,
    conn: CaptureConnection,
    *,
    source: str,
    external_id: str,
    title: str,
    text: str,
    link: str | None,
    fp: str | None = None,
    extra: dict | None = None,
) -> CaptureEvent | None:
    """Queue captured text for interpretation. Returns None when already seen (same content)."""
    text = text.strip()
    if len(text) < 3:
        return None
    ws = await workspace_of(session, conn)
    if ws is None:
        return None
    fp = fp or fingerprint(text)
    existing = await _event(session, conn, source, external_id)
    if existing is not None and existing.fingerprint == fp:
        return None

    settings = get_settings()
    text = text[: settings.import_max_text_chars]
    job = ImportJob(
        organization_id=conn.organization_id,
        created_by=conn.user_id,
        source_type=ImportSourceType(source).value,
        status=ImportStatus.PROCESSING.value,
        original_filename=title[:255],
        file_size_bytes=len(text.encode()),
        file_sha256=fingerprint(source, external_id, fp),
        default_project_id=conn.default_project_id,
        reference_date=datetime.now(resolve_zoneinfo(ws.timezone)).date(),
        timezone=ws.timezone,
        source_text=text,
        extraction_meta_json={"blocks": [{"ref": SOURCE_LABEL.get(source, source), "start": 0, "end": len(text)}]},
        options_json={
            "capture": {
                "connection_id": str(conn.id),
                "source": source,
                "auto": conn.mode == "AUTO",
                "title": title[:255],
                "link": link,
                **(extra or {}),
            }
        },
        max_attempts=settings.import_max_attempts,
    )
    try:
        async with session.begin_nested():
            session.add(job)
            await session.flush()
            if existing is None:
                existing = CaptureEvent(
                    organization_id=conn.organization_id,
                    connection_id=conn.id,
                    source=source,
                    external_id=external_id[:255],
                )
                session.add(existing)
            existing.fingerprint = fp
            existing.title = title[:255]
            existing.link = (link or "")[:1000] or None
            existing.status = "QUEUED"
            existing.import_job_id = job.id
            await session.flush()
    except IntegrityError:
        return None  # a concurrent sync recorded the same item first
    return existing


def _origin_note(source: str, title: str | None, link: str | None, detail: str | None = None) -> str:
    parts = [f"📥 Capturada automaticamente — {SOURCE_LABEL.get(source, source)}"]
    if title:
        parts.append(f"“{title}”")
    note = " · ".join(parts)
    if detail:
        note += f"\n{detail}"
    if link:
        note += f"\n{link}"
    return note


def _with_origin(description: str | None, note: str) -> str:
    base = (description or "").strip()
    text = f"{base}\n\n{note}" if base else note
    return text[:5000]


async def after_analysis(session: AsyncSession, job: ImportJob) -> None:
    """Called by the import worker after a capture job was interpreted (or failed)."""
    capture = (job.options_json or {}).get("capture")
    if not capture:
        return
    event = await session.scalar(select(CaptureEvent).where(CaptureEvent.import_job_id == job.id))
    conn = await session.get(CaptureConnection, UUID(capture["connection_id"]))
    if event is None or conn is None:
        return
    ws = await workspace_of(session, conn)
    if ws is None:
        event.status = "SKIPPED"
        return
    source = capture["source"]

    if job.status == ImportStatus.FAILED.value:
        if job.error_code == "CONTENT_INSUFFICIENT" and source == "GMAIL":
            # A labelled e-mail is a task even when its text has no recognizable action.
            event.task_id = await _create_simple_task(session, ws, conn, capture["title"], source, capture.get("link"),
                                                      capture.get("detail"))
            event.status, event.tasks_created = "CREATED", 1
        else:
            event.status = "SKIPPED"
        return
    if job.status not in (ImportStatus.READY_TO_IMPORT.value, ImportStatus.REVIEW_REQUIRED.value):
        return

    items = list(
        (await session.execute(select(ImportItem).where(ImportItem.job_id == job.id).order_by(ImportItem.position))).scalars()
    )
    note = _origin_note(source, capture.get("title"), capture.get("link"), capture.get("detail"))
    for item in items:
        data = ImportItemData.model_validate(item.data_json)
        if data.assignee_id is None:
            data.assignee_id = conn.user_id  # what arrives in my inbox is mine unless it names someone
        data.description = _with_origin(data.description, note)
        item.data_json = data.model_dump(mode="json")
        if capture.get("auto") and item.duplicates_json:
            item.duplicate_decision = DuplicateDecision.DISCARD.value
            item.selected = False
    await session.flush()

    if capture.get("auto"):
        from app.integrations.storage.local import get_storage_provider
        from app.services.imports.processing import load_org_context, revalidate_items
        from app.services.imports.resolver import has_blocking
        from app.services.imports.service import ImportService

        ctx = await load_org_context(session, job.organization_id, job.timezone)
        revalidate_items(job, items, ctx, recompute_duplicates=False)
        for item in items:
            if item.selected and has_blocking(item.warnings_json or []):
                item.selected = False
        if not any(i.selected for i in items):
            event.status = "SKIPPED"  # everything was a duplicate of existing tasks
            return
        svc = ImportService(
            session, organization_id=job.organization_id, user_id=conn.user_id, role=ws.role,
            timezone_name=job.timezone, storage=get_storage_provider(),
        )
        try:
            async with session.begin_nested():
                result = await svc.confirm(job.id, f"capture:{job.id}")
        except PulseError:
            logger.info("Capture job %s could not be auto-confirmed; left for review", job.id)
        else:
            event.tasks_created = result.created
            event.status = "CREATED" if result.created else "SKIPPED"
            event.task_id = next((i.created_task_id for i in items if i.created_task_id), None)
            return

    event.status = "REVIEW"
    from app.services.notifications import NotificationService

    n = len(items)
    await NotificationService(session, job.organization_id).notify_user(
        user_id=conn.user_id,
        notification_type=NotificationType.CAPTURE_REVIEW.value,
        title=f"{n} tarefa{'s' if n != 1 else ''} capturada{'s' if n != 1 else ''} — {SOURCE_LABEL.get(source, source)}",
        message=f"“{capture.get('title') or 'Sem título'}” está aguardando sua revisão em Importar tarefas.",
        entity_type="IMPORT_JOB",
        entity_id=job.id,
        idempotency_key=f"capture-review:{job.id}",
    )


async def _create_simple_task(
    session: AsyncSession, ws: Workspace, conn: CaptureConnection, title: str, source: str, link: str | None,
    detail: str | None,
) -> UUID:
    from app.services.task import TaskService
    from app.services.whatsapp_inbound.parser import parse_task_message

    tz = resolve_zoneinfo(ws.timezone)
    parsed = parse_task_message(title, datetime.now(tz))
    clean = parsed.title if len(parsed.title or "") >= 2 else title
    payload = TaskCreate(
        title=(clean or "Tarefa capturada")[:255].ljust(2, "."),
        description=_origin_note(source, title, link, detail),
        project_id=conn.default_project_id,
        due_at=parsed.due_local.astimezone(UTC) if parsed.due_local else None,
        due_has_time=parsed.due_has_time,
        assignee_id=conn.user_id,
    )
    created = await TaskService(session, ws.organization_id, timezone_name=ws.timezone).create_task(
        payload, actor_id=conn.user_id
    )
    return created.id


# ---------------------------------------------------------------------------- calendar

INITIAL_WINDOW = timedelta(days=14)


def _event_times(ev: dict, tz_name: str) -> tuple[datetime | None, datetime | None, bool]:
    start, end = ev.get("start") or {}, ev.get("end") or {}
    if start.get("dateTime"):
        s = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00")).astimezone(UTC)
        e = datetime.fromisoformat(end["dateTime"].replace("Z", "+00:00")).astimezone(UTC) if end.get("dateTime") else None
        return s, e, True
    if start.get("date"):
        d = date.fromisoformat(start["date"])
        due, _ = TaskDeadlineService.to_storage_utc(d, None, tz_name)
        return due, None, False
    return None, None, False


def _declined(ev: dict, email: str | None) -> bool:
    for a in ev.get("attendees") or []:
        if a.get("self") or (email and a.get("email", "").lower() == email.lower()):
            return a.get("responseStatus") == "declined"
    return False


async def upsert_calendar_event(
    session: AsyncSession, conn: CaptureConnection, ev: dict, *, initial: bool, now: datetime | None = None
) -> str:
    """Create / move / cancel the task that mirrors one calendar event. Returns what happened."""
    from app.services.task import TaskService

    now = now or datetime.now(UTC)
    event_id = str(ev.get("id") or "")
    if not event_id:
        return "ignored"
    existing = await _event(session, conn, "CALENDAR", event_id)
    task = await session.get(Task, existing.task_id) if existing and existing.task_id else None
    ws = await workspace_of(session, conn)
    if ws is None:
        return "ignored"
    tasks = TaskService(session, ws.organization_id, timezone_name=ws.timezone)
    open_task = task is not None and task.status not in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value)

    cancelled = ev.get("status") == "cancelled" or _declined(ev, conn.google_email)
    if cancelled:
        if open_task and await _safe_update(tasks, task.id, TaskUpdate(status=TaskStatus.CANCELLED), conn, ws):
            existing.status = "CANCELLED"
            return "cancelled"
        return "ignored"

    summary = (ev.get("summary") or "").strip() or "Compromisso"
    keyword = (conn.calendar_keyword or "").strip()
    if keyword and keyword.lower() not in f"{summary} {ev.get('description') or ''}".lower():
        return "ignored"
    if ev.get("eventType") in ("workingLocation", "outOfOffice", "focusTime"):
        return "ignored"
    due, end, has_time = _event_times(ev, ws.timezone)
    if due is None:
        return "ignored"

    title = summary.replace(keyword, "").strip(" -–:") if keyword else summary
    title = (title or summary)[:255].ljust(2, ".")
    where = ev.get("location")
    detail = f"📍 {where}" if where else None
    if ev.get("hangoutLink"):
        detail = (detail + "\n" if detail else "") + f"🎥 {ev['hangoutLink']}"
    fp = fingerprint(title, due.isoformat(), str(has_time), where or "", ev.get("hangoutLink") or "")

    if task is not None:
        if not open_task or (existing.fingerprint == fp):
            return "unchanged"
        if not await _safe_update(tasks, task.id, TaskUpdate(title=title, due_at=due, due_has_time=has_time), conn, ws):
            return "unchanged"
        existing.fingerprint, existing.status, existing.title = fp, "UPDATED", title
        return "updated"
    if existing is not None and existing.status in ("CREATED", "UPDATED", "CANCELLED"):
        return "unchanged"  # its task was deleted in PULSE: respect that, do not bring it back

    # New event: only future ones (and, right after connecting, only the next two weeks).
    reference_end = end or due
    if reference_end < now or (initial and due > now + INITIAL_WINDOW):
        return "ignored"
    description = (ev.get("description") or "").strip()
    if "<" in description:
        from app.services.capture.text import html_to_text

        description = html_to_text(description)
    payload = TaskCreate(
        title=title,
        description=_with_origin(description[:3000], _origin_note("CALENDAR", summary, ev.get("htmlLink"), detail)),
        project_id=conn.default_project_id,
        due_at=due,
        due_has_time=has_time,
        assignee_id=conn.user_id,
    )
    try:
        async with session.begin_nested():
            created = await tasks.create_task(payload, actor_id=conn.user_id)
            if existing is None:
                existing = CaptureEvent(
                    organization_id=conn.organization_id, connection_id=conn.id, source="CALENDAR",
                    external_id=event_id[:255],
                )
                session.add(existing)
            existing.task_id, existing.fingerprint, existing.title = created.id, fp, title
            existing.link, existing.status, existing.tasks_created = (ev.get("htmlLink") or "")[:1000] or None, "CREATED", 1
            await session.flush()
    except IntegrityError:
        return "ignored"
    return "created"


async def _safe_update(tasks, task_id: UUID, payload: TaskUpdate, conn: CaptureConnection, ws: Workspace) -> bool:
    try:
        async with tasks.session.begin_nested():
            await tasks.update_task(task_id, payload, conn.user_id, ws.role)
        return True
    except PulseError as exc:  # e.g. the task now depends on others or permissions changed
        logger.info("Capture: calendar change not applied to task %s (%s)", task_id, exc.code)
        return False


def new_channel_id() -> str:
    return uuid.uuid4().hex

