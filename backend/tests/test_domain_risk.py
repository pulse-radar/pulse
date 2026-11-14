from app.domain.enums import DeadlineState, RiskLevel, TaskPriority
from app.domain.risk import RiskInput, TaskRiskService


def test_risk_calculation_levels() -> None:
    completed = TaskRiskService.calculate(
        RiskInput(deadline_state=DeadlineState.COMPLETED, priority=TaskPriority.URGENT)
    )
    assert completed.score == 0
    assert completed.level == RiskLevel.LOW

    low_task = TaskRiskService.calculate(
        RiskInput(deadline_state=DeadlineState.NORMAL, priority=TaskPriority.LOW, has_assignee=True)
    )
    assert low_task.level == RiskLevel.LOW

    critical_task = TaskRiskService.calculate(
        RiskInput(
            deadline_state=DeadlineState.OVERDUE,
            priority=TaskPriority.URGENT,
            has_assignee=False,
            blocked_by_count=1,
        )
    )
    assert critical_task.score >= 80
    assert critical_task.level == RiskLevel.CRITICAL
    assert "unassigned" in critical_task.factors

