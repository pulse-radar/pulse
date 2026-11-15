"""Central Reminder Scheduling Engine for PULSE."""

from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import TaskDeadlineService, resolve_zoneinfo
from app.domain.enums import TaskStatus
from app.models.notification import NotificationPreference, TaskReminder
from app.models.task import Task, TaskAssignee

DEFAULT_OFFSETS_DAYS = [7, 5, 3, 1, 0, -1]


def offset_to_rule_code(offset_days: int) -> str:
    if offset_days == 0:
        return "TODAY"
    if offset_days < 0:
        return f"OVERDUE_{abs(offset_days)}D" if abs(offset_days) > 1 else "OVERDUE"
    return f"{offset_days}D"


class ReminderSchedulerService:
    """
    Synchronizes persisted TaskReminder rows in PostgreSQL whenever a task's
    deadline, status, or assignees change.

    - Completed/cancelled or dateless tasks cancel all future PENDING reminders.
    - Changing due_at cancels future PENDING reminders and creates the new schedule,
      while preserving SENT reminder history.
    - Respects each recipient's configured timezone, preferred_hour, preferred_minute,
      and active offsets_days.
    """

    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id

    async def _cancel_pending_for_task(self, task_id: UUID) -> None:
        await self.session.execute(
            update(TaskReminder)
            .where(
                TaskReminder.organization_id == self.organization_id,
                TaskReminder.task_id == task_id,
                TaskReminder.status == "PENDING",
            )
            .values(status="CANCELLED")
        )
        await self.session.flush()

    async def _get_or_default_pref(self, user_id: UUID) -> NotificationPreference:
        res = await self.session.execute(
            select(NotificationPreference).where(
                NotificationPreference.organization_id == self.organization_id,
                NotificationPreference.user_id == user_id,
            )
        )
        pref = res.scalar_one_or_none()
        if pref is not None:
            return pref
        return NotificationPreference(
            organization_id=self.organization_id,
            user_id=user_id,
            timezone="America/Sao_Paulo",
            preferred_hour=9,
            preferred_minute=0,
            offsets_days=list(DEFAULT_OFFSETS_DAYS),
            notify_assigned=True,
            notify_participating=True,
            notify_project_watched=False,
            in_app_enabled=True,
            whatsapp_enabled=False,
            email_enabled=False,
        )

    async def sync_task_reminders(self, task: Task, now: datetime | None = None) -> list[TaskReminder]:
        await self._cancel_pending_for_task(task.id)

        if task.due_at is None or task.status in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
            return []

        assignees_res = await self.session.execute(
            select(TaskAssignee.user_id, TaskAssignee.role).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.task_id == task.id,
            )
        )
        assignee_rows = assignees_res.all()
        if not assignee_rows:
            return []

        current_utc = TaskDeadlineService._ensure_utc(now or datetime.now(UTC))
        due_utc = TaskDeadlineService._ensure_utc(task.due_at)

        existing_res = await self.session.execute(
            select(TaskReminder).where(
                TaskReminder.organization_id == self.organization_id,
                TaskReminder.task_id == task.id,
            )
        )
        existing_reminders = list(existing_res.scalars().all())
        existing_keys = {
            (r.rule_code, TaskDeadlineService._ensure_utc(r.scheduled_for), r.user_id)
            for r in existing_reminders
        }

        created: list[TaskReminder] = []

        for user_id, role in assignee_rows:
            pref = await self._get_or_default_pref(user_id)
            if not pref.in_app_enabled:
                continue
            if role == "ASSIGNEE" and not pref.notify_assigned:
                continue
            if role != "ASSIGNEE" and not pref.notify_participating:
                continue

            tz = resolve_zoneinfo(pref.timezone)
            due_local = due_utc.astimezone(tz)
            due_local_date = due_local.date()
            current_local_date = current_utc.astimezone(tz).date()

            for offset in pref.offsets_days:
                target_date = due_local_date - timedelta(days=offset)
                # Skip reminders whose calendar day is already strictly in the past
                if target_date < current_local_date:
                    continue

                scheduled_local = datetime.combine(
                    target_date,
                    time(pref.preferred_hour, pref.preferred_minute),
                    tzinfo=tz,
                )
                scheduled_utc = scheduled_local.astimezone(UTC)
                rule_code = f"{offset_to_rule_code(offset)}:{str(user_id)[:8]}"

                key = (rule_code, scheduled_utc, user_id)
                if key in existing_keys:
                    # Re-activate if it was previously cancelled for the exact same slot?
                    # No, only keep if not already SENT; if CANCELLED for same key, create?
                    # UniqueConstraint is on (task_id, rule_code, scheduled_for), so reactivate if CANCELLED.
                    for r in existing_reminders:
                        if (
                            r.rule_code == rule_code
                            and TaskDeadlineService._ensure_utc(r.scheduled_for) == scheduled_utc
                            and r.status == "CANCELLED"
                        ):
                            r.status = "PENDING"
                            r.attempts = 0
                            r.last_error = None
                            created.append(r)
                    continue

                reminder = TaskReminder(
                    organization_id=self.organization_id,
                    task_id=task.id,
                    user_id=user_id,
                    rule_code=rule_code,
                    scheduled_for=scheduled_utc,
                    status="PENDING",
                )
                self.session.add(reminder)
                existing_keys.add(key)
                created.append(reminder)

        await self.session.flush()
        return created

