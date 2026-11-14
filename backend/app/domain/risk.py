"""Dedicated Risk Engine for PULSE."""

from dataclasses import dataclass

from app.domain.enums import DeadlineState, RiskLevel, TaskPriority


@dataclass(frozen=True)
class RiskInput:
    deadline_state: DeadlineState
    priority: TaskPriority
    has_assignee: bool = True
    pending_subtasks: int = 0
    total_subtasks: int = 0
    blocked_by_count: int = 0
    blocking_count: int = 0


@dataclass(frozen=True)
class RiskAssessment:
    score: int  # 0 to 100
    level: RiskLevel
    factors: tuple[str, ...]


class TaskRiskService:
    """
    Calculates real operational risk (0–100) from objective task signals.
    Never generates arbitrary scores without underlying domain factors.
    """

    _DEADLINE_WEIGHTS: dict[DeadlineState, int] = {
        DeadlineState.COMPLETED: 0,
        DeadlineState.NO_DUE_DATE: 5,
        DeadlineState.NORMAL: 10,
        DeadlineState.ATTENTION: 22,
        DeadlineState.UPCOMING: 35,
        DeadlineState.TOMORROW: 45,
        DeadlineState.TODAY: 55,
        DeadlineState.OVERDUE: 70,
    }

    _PRIORITY_WEIGHTS: dict[TaskPriority, int] = {
        TaskPriority.LOW: 0,
        TaskPriority.MEDIUM: 5,
        TaskPriority.HIGH: 12,
        TaskPriority.URGENT: 20,
    }

    @classmethod
    def calculate(cls, data: RiskInput) -> RiskAssessment:
        if data.deadline_state == DeadlineState.COMPLETED:
            return RiskAssessment(score=0, level=RiskLevel.LOW, factors=())

        score = 0
        factors: list[str] = []

        deadline_pts = cls._DEADLINE_WEIGHTS[data.deadline_state]
        score += deadline_pts
        if data.deadline_state in (
            DeadlineState.OVERDUE,
            DeadlineState.TODAY,
            DeadlineState.TOMORROW,
            DeadlineState.UPCOMING,
        ):
            factors.append(f"deadline:{data.deadline_state.value}")

        priority_pts = cls._PRIORITY_WEIGHTS[data.priority]
        score += priority_pts
        if data.priority in (TaskPriority.HIGH, TaskPriority.URGENT):
            factors.append(f"priority:{data.priority.value}")

        if not data.has_assignee:
            score += 12
            factors.append("unassigned")

        if data.blocked_by_count > 0:
            score += min(15, data.blocked_by_count * 7)
            factors.append("blocked_by_dependencies")

        if data.blocking_count > 0:
            score += min(10, data.blocking_count * 5)
            factors.append("blocks_other_tasks")

        if data.total_subtasks > 0 and data.pending_subtasks > 0:
            pending_ratio = data.pending_subtasks / data.total_subtasks
            if pending_ratio >= 0.5 and data.deadline_state in (
                DeadlineState.TODAY,
                DeadlineState.TOMORROW,
                DeadlineState.OVERDUE,
            ):
                score += 8
                factors.append("high_pending_subtasks")

        bounded = max(0, min(100, score))

        if bounded >= 80:
            level = RiskLevel.CRITICAL
        elif bounded >= 60:
            level = RiskLevel.HIGH
        elif bounded >= 30:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        return RiskAssessment(score=bounded, level=level, factors=tuple(factors))

