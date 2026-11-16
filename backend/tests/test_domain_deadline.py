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



def test_date_only_deadline_is_not_overdue_in_the_brazilian_evening() -> None:
    """Regression: date-only tasks used to expire at 21:00 in Brasília (UTC midnight)."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo

    from app.domain.deadline import TaskDeadlineService as _S
    from app.domain.enums import DeadlineState as _D
    from app.domain.enums import TaskStatus as _T

    sp = ZoneInfo("America/Sao_Paulo")
    due = _dt(2026, 11, 15, 12, 0, tzinfo=sp)
    at_22h = _dt(2026, 11, 15, 22, 0, tzinfo=sp)
    state = _S.evaluate(due_at=due, status=_T.TODO, now=at_22h, due_has_time=False).state
    assert state == _D.TODAY
    after_midnight = _dt(2026, 11, 16, 0, 30, tzinfo=sp)
    assert _S.evaluate(due_at=due, status=_T.TODO, now=after_midnight, due_has_time=False).state == _D.OVERDUE
