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
    overdue_days: int = 0
    is_blocked_status: bool = False
    project_overdue_count: int = 0


@dataclass(frozen=True)
class RiskAssessment:
    score: int  # 0 to 100
    level: RiskLevel
    factors: tuple[str, ...]
    reasons: tuple[str, ...] = ()


class TaskRiskService:
    """
    Calculates real operational risk (0–100) from objective task signals.
    Produces both machine-readable factor codes and human-readable explanations.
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
            return RiskAssessment(score=0, level=RiskLevel.LOW, factors=(), reasons=())

        score = 0
        factors: list[str] = []
        reasons: list[str] = []

        deadline_pts = cls._DEADLINE_WEIGHTS[data.deadline_state]
        score += deadline_pts
        if data.deadline_state == DeadlineState.OVERDUE:
            factors.append("deadline:OVERDUE")
            if data.overdue_days > 0:
                score += min(10, data.overdue_days * 2)
                reasons.append(f"Tarefa está atrasada há {data.overdue_days} dia(s).")
            else:
                reasons.append("Tarefa já ultrapassou o prazo de vencimento.")
        elif data.deadline_state == DeadlineState.TODAY:
            factors.append("deadline:TODAY")
            reasons.append("Prazo vence hoje.")
        elif data.deadline_state == DeadlineState.TOMORROW:
            factors.append("deadline:TOMORROW")
            reasons.append("Prazo vence amanhã.")
        elif data.deadline_state == DeadlineState.UPCOMING:
            factors.append("deadline:UPCOMING")
            reasons.append("Prazo vence nos próximos dias.")

        priority_pts = cls._PRIORITY_WEIGHTS[data.priority]
        score += priority_pts
        if data.priority == TaskPriority.URGENT:
            factors.append("priority:URGENT")
            reasons.append("Prioridade definida como urgente.")
        elif data.priority == TaskPriority.HIGH:
            factors.append("priority:HIGH")
            reasons.append("Prioridade alta.")

        if not data.has_assignee:
            score += 12
            factors.append("unassigned")
            reasons.append("Tarefa ainda não possui responsável atribuído.")

        if data.is_blocked_status:
            score += 10
            factors.append("status:BLOCKED")
            reasons.append("Execução marcada como bloqueada.")

        if data.blocked_by_count > 0:
            score += min(15, data.blocked_by_count * 7)
            factors.append("blocked_by_dependencies")
            reasons.append(
                f"Conclusão depende de {data.blocked_by_count} tarefa(s) ainda aberta(s)."
            )

        if data.blocking_count > 0:
            score += min(10, data.blocking_count * 5)
            factors.append("blocks_other_tasks")
            reasons.append(
                f"Atraso impacta {data.blocking_count} outra(s) tarefa(s) dependente(s)."
            )

        if data.total_subtasks > 0 and data.pending_subtasks > 0:
            pending_ratio = data.pending_subtasks / data.total_subtasks
            if pending_ratio >= 0.5 and data.deadline_state in (
                DeadlineState.TODAY,
                DeadlineState.TOMORROW,
                DeadlineState.OVERDUE,
            ):
                score += 8
                factors.append("high_pending_subtasks")
                reasons.append(
                    f"Existem {data.pending_subtasks} de {data.total_subtasks} etapas de checklist pendentes perto do prazo."
                )

        if data.project_overdue_count >= 3:
            score += 6
            factors.append("project_at_risk")
            reasons.append(
                f"Projeto possui {data.project_overdue_count} tarefas em atraso."
            )

        bounded = max(0, min(100, score))

        if bounded >= 80:
            level = RiskLevel.CRITICAL
        elif bounded >= 60:
            level = RiskLevel.HIGH
        elif bounded >= 30:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        return RiskAssessment(
            score=bounded,
            level=level,
            factors=tuple(factors),
            reasons=tuple(reasons),
        )
