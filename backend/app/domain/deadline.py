"""Dedicated Deadline Engine for PULSE."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.enums import DeadlineState, TaskStatus

# Workspace default (organizations.default_timezone); date-only deadlines end at local midnight.
DEFAULT_TIMEZONE = "America/Sao_Paulo"


def resolve_zoneinfo(tz_name: str | None) -> ZoneInfo:
    if not tz_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def is_valid_timezone(tz_name: str) -> bool:
    try:
        ZoneInfo(tz_name)
        return True
    except ZoneInfoNotFoundError:
        return False


@dataclass(frozen=True)
class DeadlineAssessment:
    state: DeadlineState
    due_at: datetime | None
    seconds_remaining: int | None
    overdue_seconds: int | None
    days_until_due: int | None
    due_has_time: bool = True
    timezone_name: str = DEFAULT_TIMEZONE


class TaskDeadlineService:
    """
    Pure domain service that evaluates temporal deadline state.

    All deadline rules live here — never scattered across endpoints or workers.
    """

    ATTENTION_THRESHOLD_DAYS = 7
    UPCOMING_THRESHOLD_DAYS = 3

    @classmethod
    def evaluate(
        cls,
        due_at: datetime | None,
        status: TaskStatus = TaskStatus.TODO,
        now: datetime | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
        due_has_time: bool = True,
    ) -> DeadlineAssessment:
        if status in (TaskStatus.DONE, TaskStatus.CANCELLED):
            return DeadlineAssessment(
                state=DeadlineState.COMPLETED,
                due_at=due_at,
                seconds_remaining=None,
                overdue_seconds=None,
                days_until_due=None,
                due_has_time=due_has_time,
                timezone_name=timezone_name,
            )

        if due_at is None:
            return DeadlineAssessment(
                state=DeadlineState.NO_DUE_DATE,
                due_at=None,
                seconds_remaining=None,
                overdue_seconds=None,
                days_until_due=None,
                due_has_time=due_has_time,
                timezone_name=timezone_name,
            )

        tz = resolve_zoneinfo(timezone_name)
        current_utc = cls._ensure_utc(now or datetime.now(UTC))
        target_utc = cls._ensure_utc(due_at)

        current_local = current_utc.astimezone(tz)
        target_local = target_utc.astimezone(tz)

        if not due_has_time:
            # Date-only deadlines expire at the end of the local calendar day (23:59:59).
            effective_target_local = datetime.combine(
                target_local.date(), time(23, 59, 59), tzinfo=tz
            )
            effective_target_utc = effective_target_local.astimezone(UTC)
        else:
            effective_target_utc = target_utc

        delta: timedelta = effective_target_utc - current_utc
        total_seconds = int(delta.total_seconds())
        day_diff = (target_local.date() - current_local.date()).days

        if total_seconds < 0:
            return DeadlineAssessment(
                state=DeadlineState.OVERDUE,
                due_at=target_utc,
                seconds_remaining=0,
                overdue_seconds=abs(total_seconds),
                days_until_due=day_diff,
                due_has_time=due_has_time,
                timezone_name=timezone_name,
            )

        if day_diff <= 0:
            state = DeadlineState.TODAY
        elif day_diff == 1:
            state = DeadlineState.TOMORROW
        elif day_diff <= cls.UPCOMING_THRESHOLD_DAYS:
            state = DeadlineState.UPCOMING
        elif day_diff <= cls.ATTENTION_THRESHOLD_DAYS:
            state = DeadlineState.ATTENTION
        else:
            state = DeadlineState.NORMAL

        return DeadlineAssessment(
            state=state,
            due_at=target_utc,
            seconds_remaining=total_seconds,
            overdue_seconds=0,
            days_until_due=day_diff,
            due_has_time=due_has_time,
            timezone_name=timezone_name,
        )

    # Local wall-clock hour used to persist date-only deadlines. Noon keeps the
    # calendar date stable when the instant is viewed from any timezone within
    # UTC±11, while `due_has_time=False` makes `evaluate` treat it as end-of-day.
    DATE_ONLY_ANCHOR = time(12, 0)

    @classmethod
    def to_storage_utc(
        cls,
        local_date: date,
        local_time: time | None,
        timezone_name: str,
    ) -> tuple[datetime, bool]:
        """
        Convert a user-facing local date (+ optional time) into the UTC instant
        persisted on `Task.due_at`, plus the matching `due_has_time` flag.

        Date-only values never become an arbitrary timestamp: they are anchored
        at DATE_ONLY_ANCHOR and flagged `due_has_time=False`, so `evaluate`
        applies the end-of-local-day rule.
        """
        tz = resolve_zoneinfo(timezone_name)
        has_time = local_time is not None
        wall = local_time if local_time is not None else cls.DATE_ONLY_ANCHOR
        local_dt = datetime.combine(local_date, wall.replace(tzinfo=None), tzinfo=tz)
        return local_dt.astimezone(UTC), has_time

    @staticmethod
    def _ensure_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
