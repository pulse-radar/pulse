"""Excel export of tasks (same filters as the task list)."""

from __future__ import annotations

import io
from datetime import UTC, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.domain.deadline import DEFAULT_TIMEZONE, resolve_zoneinfo
from app.schemas.task import TaskResponse

MAX_ROWS = 5000
STATUS_PT = {
    "TODO": "A fazer",
    "IN_PROGRESS": "Em andamento",
    "IN_REVIEW": "Em revisão",
    "BLOCKED": "Bloqueada",
    "DONE": "Concluída",
    "CANCELLED": "Cancelada",
}
PRIORITY_PT = {"URGENT": "Urgente", "HIGH": "Alta", "MEDIUM": "Média", "LOW": "Baixa"}
DEADLINE_PT = {
    "OVERDUE": "Atrasada",
    "TODAY": "Vence hoje",
    "TOMORROW": "Vence amanhã",
    "UPCOMING": "Próxima",
    "NORMAL": "No prazo",
    "COMPLETED": "Concluída",
    "NO_DUE_DATE": "Sem prazo",
}
APPROVAL_PT = {"PENDING": "Aguardando aprovação", "APPROVED": "Aprovada", "REJECTED": "Devolvida"}
COLUMNS = [
    ("Tarefa", 46),
    ("Status", 15),
    ("Prioridade", 11),
    ("Responsável", 24),
    ("Projeto", 24),
    ("Prazo", 17),
    ("Situação", 15),
    ("Progresso", 10),
    ("Checklist", 10),
    ("Etiquetas", 22),
    ("Aprovação", 20),
    ("Criada em", 17),
    ("Concluída em", 17),
    ("Link", 40),
]


def safe_cell(value):
    """Text starting with = + - @ would be run as a formula by Excel: keep it as plain text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def build_tasks_xlsx(tasks: list[TaskResponse], *, title: str, timezone_name: str | None, frontend_url: str) -> bytes:
    tz = resolve_zoneinfo(timezone_name or DEFAULT_TIMEZONE)

    def local(dt: datetime | None):
        if dt is None:
            return None
        return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).astimezone(tz).replace(tzinfo=None)

    wb = Workbook()
    ws = wb.active
    ws.title = "Tarefas"
    ws.append([f"PULSE · {title}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Gerado em {datetime.now(tz):%d/%m/%Y %H:%M} · {len(tasks)} tarefa(s)"])
    ws["A2"].font = Font(italic=True, color="666666")
    ws.append([])
    header_row = 4
    ws.append([name for name, _ in COLUMNS])
    for i, (_, width) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=header_row, column=i)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = width

    for t in tasks[:MAX_ROWS]:
        due = local(t.due_at)
        ws.append(
            [
                safe_cell(t.title),
                STATUS_PT.get(t.status.value, t.status.value),
                PRIORITY_PT.get(t.priority.value, t.priority.value),
                safe_cell(t.assignee.full_name) if t.assignee else "",
                safe_cell(t.project.name) if t.project else "",
                due if (due and t.due_has_time) else (due.date() if due else None),
                DEADLINE_PT.get(str(getattr(t.deadline_state, "value", t.deadline_state)), ""),
                (t.progress_percent / 100) if t.progress_percent is not None else None,
                f"{t.checklist_completed}/{t.checklist_total}" if t.checklist_total else "",
                safe_cell(", ".join(lbl.name for lbl in t.labels)),
                APPROVAL_PT.get(t.approval_status or "", ""),
                local(t.created_at),
                local(t.completed_at),
                f"{frontend_url.rstrip('/')}/tasks?task={t.id}",
            ]
        )
        r = ws.max_row
        if t.due_has_time and due:
            ws.cell(row=r, column=6).number_format = "dd/mm/yyyy hh:mm"
        elif due:
            ws.cell(row=r, column=6).number_format = "dd/mm/yyyy"
        ws.cell(row=r, column=8).number_format = "0%"
        ws.cell(row=r, column=12).number_format = "dd/mm/yyyy hh:mm"
        ws.cell(row=r, column=13).number_format = "dd/mm/yyyy hh:mm"
        if str(getattr(t.deadline_state, "value", t.deadline_state)) == "OVERDUE":
            ws.cell(row=r, column=7).font = Font(color="DC2626", bold=True)

    ws.freeze_panes = ws.cell(row=header_row + 1, column=2)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(COLUMNS))}{max(ws.max_row, header_row)}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
