from datetime import UTC, datetime, timedelta

from app.domain.deadline import TaskDeadlineService
from app.domain.enums import DeadlineState, TaskStatus


def test_deadline_states() -> None:
    now = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)

    assert TaskDeadlineService.evaluate(None, TaskStatus.TODO, now).state == DeadlineState.NO_DUE_DATE
    assert TaskDeadlineService.evaluate(now - timedelta(hours=2), TaskStatus.DONE, now).state == DeadlineState.COMPLETED
    assert TaskDeadlineService.evaluate(now - timedelta(minutes=1), TaskStatus.IN_PROGRESS, now).state == DeadlineState.OVERDUE
    assert TaskDeadlineService.evaluate(now + timedelta(hours=4), TaskStatus.TODO, now).state == DeadlineState.TODAY
    assert TaskDeadlineService.evaluate(now + timedelta(days=1), TaskStatus.TODO, now).state == DeadlineState.TOMORROW
    assert TaskDeadlineService.evaluate(now + timedelta(days=3), TaskStatus.TODO, now).state == DeadlineState.UPCOMING
    assert TaskDeadlineService.evaluate(now + timedelta(days=6), TaskStatus.TODO, now).state == DeadlineState.ATTENTION
    assert TaskDeadlineService.evaluate(now + timedelta(days=12), TaskStatus.TODO, now).state == DeadlineState.NORMAL

