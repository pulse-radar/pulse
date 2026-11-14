"""Dedicated Deadline Engine for PULSE."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.domain.enums import DeadlineState, TaskStatus


@dataclass(frozen=True)
class DeadlineAssessment:
    state: DeadlineState
    due_at: datetime | None
    seconds_remaining: int | None
    overdue_seconds: int | None
    days_until_due: int | None


class TaskDeadlineService:
    """
    Pure domain service that evaluates temporal deadline state.

    All deadline rules live here — never scattered across endpoints.
    """

    ATTENTION_THRESHOLD_DAYS = 7
    UPCOMING_THRESHOLD_DAYS = 3

    @classmethod
    def evaluate(
        cls,
        due_at: datetime | None,
        status: TaskStatus = TaskStatus.TODO,
        now: datetime | None = None,
    ) -> DeadlineAssessment:
        if status == TaskStatus.DONE:
            return DeadlineAssessment(
                state=DeadlineState.COMPLETED,
                due_at=due_at,
                seconds_remaining=None,
                overdue_seconds=None,
                days_until_due=None,
            )

        if due_at is None:
            return DeadlineAssessment(
                state=DeadlineState.NO_DUE_DATE,
                due_at=None,
                seconds_remaining=None,
                overdue_seconds=None,
                days_until_due=None,
            )

        current = cls._ensure_utc(now or datetime.now(UTC))
        target = cls._ensure_utc(due_at)

        delta: timedelta = target - current
        total_seconds = int(delta.total_seconds())

        if total_seconds < 0:
            return DeadlineAssessment(
                state=DeadlineState.OVERDUE,
                due_at=target,
                seconds_remaining=0,
                overdue_seconds=abs(total_seconds),
                days_until_due=(target.date() - current.date()).days,
            )

        day_diff = (target.date() - current.date()).days

        if day_diff == 0:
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
            due_at=target,
            seconds_remaining=total_seconds,
            overdue_seconds=0,
            days_until_due=day_diff,
        )

    @staticmethod
    def _ensure_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

