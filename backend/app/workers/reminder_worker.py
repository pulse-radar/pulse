"""Asynchronous, idempotent, recoverable Reminder & Outbox Worker for PULSE."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.redis import redis_manager
from app.domain.deadline import TaskDeadlineService
from app.domain.enums import TaskStatus
from app.models.notification import TaskReminder
from app.models.task import Task
from app.services.notifications import NotificationService

logger = logging.getLogger("pulse.worker.reminders")


def _reminder_copy(rule_code: str, task_title: str) -> tuple[str, str, str]:
    base = rule_code.split(":", 1)[0]
    if base == "TODAY":
        return (
            "REMINDER_TODAY",
            "Tarefa vence hoje",
            f"A tarefa \"{task_title}\" vence hoje.",
        )
    if base.startswith("OVERDUE"):
        return (
            "REMINDER_OVERDUE",
            "Tarefa atrasada",
            f"A tarefa \"{task_title}\" está atrasada e requer atenção.",
        )
    return (
        "REMINDER_UPCOMING",
        "Lembrete de prazo próximo",
        f"A tarefa \"{task_title}\" está próxima do vencimento ({base}).",
    )


async def process_due_reminders(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    limit: int = 100,
) -> dict[str, int]:
    """
    Processes all due PENDING (or retryable) TaskReminders in PostgreSQL.
    PostgreSQL is the source of truth; Redis is never required for durability.
    """
    current_utc = TaskDeadlineService._ensure_utc(now or datetime.now(UTC))

    stmt = (
        select(TaskReminder)
        .where(
            TaskReminder.status == "PENDING",
            TaskReminder.scheduled_for <= current_utc,
        )
        .order_by(TaskReminder.scheduled_for.asc())
        .limit(limit)
    )

    dialect_name = session.bind.dialect.name if session.bind is not None else ""
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    res = await session.execute(stmt)
    reminders = list(res.scalars().all())

    stats = {"processed": 0, "sent": 0, "cancelled": 0, "failed": 0}

    for rem in reminders:
        stats["processed"] += 1
        if rem.next_retry_at is not None:
            retry_at = TaskDeadlineService._ensure_utc(rem.next_retry_at)
            if retry_at > current_utc:
                continue

        try:
            task_res = await session.execute(
                select(Task).where(
                    Task.id == rem.task_id,
                    Task.organization_id == rem.organization_id,
                )
            )
            task = task_res.scalar_one_or_none()
            if (
                task is None
                or task.due_at is None
                or task.status in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value)
                or rem.user_id is None
            ):
                rem.status = "CANCELLED"
                stats["cancelled"] += 1
                continue

            notif_type, title, message = _reminder_copy(rem.rule_code, task.title)
            notif_svc = NotificationService(session, rem.organization_id)
            await notif_svc.notify_user(
                user_id=rem.user_id,
                notification_type=notif_type,
                title=title,
                message=message,
                entity_type="TASK",
                entity_id=task.id,
                idempotency_key=f"rem:{rem.id}",
                metadata_json={"rule_code": rem.rule_code, "task_id": str(task.id)},
                reminder_id=rem.id,
            )
            rem.status = "SENT"
            rem.sent_at = current_utc
            rem.attempts += 1
            rem.last_error = None
            stats["sent"] += 1
        except Exception as exc:  # noqa: BLE001
            rem.attempts += 1
            rem.last_error = str(exc)[:500]
            if rem.attempts >= rem.max_attempts:
                rem.status = "FAILED"
                stats["failed"] += 1
            else:
                backoff_minutes = min(60, 2 ** rem.attempts)
                rem.next_retry_at = current_utc + timedelta(minutes=backoff_minutes)
            logger.exception("Failed processing reminder %s", rem.id)

    await session.flush()
    return stats


async def run_once() -> dict[str, int]:
    """Acquire optional Redis lock and process one batch."""
    lock_acquired = True
    try:
        client = redis_manager.get_client()  # synchronous accessor; None when Redis is disabled
        if client is not None:
            lock_acquired = bool(
                await client.set("pulse:worker:reminders:lock", "1", ex=25, nx=True)
            )
    except Exception:
        # Redis unavailable: Postgres FOR UPDATE SKIP LOCKED still guarantees safety.
        lock_acquired = True

    if not lock_acquired:
        return {"processed": 0, "sent": 0, "cancelled": 0, "failed": 0}

    async with async_session_factory() as session:
        async with session.begin():
            return await process_due_reminders(session)


async def run_worker_loop(poll_interval_seconds: int = 30) -> None:
    logger.info("PULSE reminder worker started (poll=%ss)", poll_interval_seconds)
    while True:
        try:
            stats = await run_once()
            if stats["processed"] > 0:
                logger.info("Processed reminder batch: %s", stats)
        except Exception:  # noqa: BLE001
            logger.exception("Reminder worker tick error")
        await asyncio.sleep(poll_interval_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker_loop())
