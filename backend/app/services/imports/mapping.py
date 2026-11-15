"""Column mapping for XLSX/CSV: suggestion (never imposed) and row -> candidate conversion."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from app.domain.enums import FieldSource, TaskPriority, TaskStatus
from app.domain.import_dates import DateFormat, find_times, parse_cell_date
from app.services.imports.extractors import TabularData, display_cell
from app.services.imports.interpretation import CandidateDate, CandidateTask, _clean_title, norm

PulseField = Literal[
    "title", "description", "project", "assignee", "priority", "status",
    "start_date", "due_date", "due_time", "checklist", "labels", "notes",
]

PULSE_FIELDS: list[PulseField] = [
    "title", "description", "project", "assignee", "priority", "status",
    "start_date", "due_date", "due_time", "checklist", "labels", "notes",
]

FIELD_SYNONYMS: dict[PulseField, list[str]] = {
    "title": ["titulo", "tarefa", "atividade", "acao", "item", "task", "title", "assunto", "demanda", "nome da tarefa", "o que"],
    "description": ["descricao", "detalhes", "description", "details", "detalhamento"],
    "project": ["projeto", "project", "iniciativa", "programa"],
    "assignee": ["responsavel", "dono", "owner", "assignee", "executor", "encarregado", "atribuido a", "quem"],
    "priority": ["prioridade", "urgencia", "priority", "criticidade", "importancia"],
    "status": ["status", "situacao", "estado", "andamento", "fase", "state"],
    "start_date": ["inicio", "data de inicio", "data inicio", "start", "comeco", "data inicial"],
    "due_date": ["prazo", "vencimento", "data limite", "data final", "entrega", "data de entrega", "deadline", "due", "due date", "data", "data prevista", "termino", "previsao"],
    "due_time": ["hora", "horario", "time", "hora limite"],
    "checklist": ["checklist", "subtarefas", "etapas", "passos", "subtasks"],
    "labels": ["etiquetas", "etiqueta", "tags", "tag", "categoria", "labels", "rotulos"],
    "notes": ["observacoes", "observacao", "obs", "notas", "comentarios", "notes"],
}

PRIORITY_VALUES: dict[str, TaskPriority] = {
    "urgente": TaskPriority.URGENT, "urgent": TaskPriority.URGENT, "critica": TaskPriority.URGENT,
    "critico": TaskPriority.URGENT, "altissima": TaskPriority.URGENT, "p0": TaskPriority.URGENT,
    "p1": TaskPriority.URGENT,
    "alta": TaskPriority.HIGH, "alto": TaskPriority.HIGH, "high": TaskPriority.HIGH, "p2": TaskPriority.HIGH,
    "media": TaskPriority.MEDIUM, "medio": TaskPriority.MEDIUM, "normal": TaskPriority.MEDIUM,
    "medium": TaskPriority.MEDIUM, "p3": TaskPriority.MEDIUM,
    "baixa": TaskPriority.LOW, "baixo": TaskPriority.LOW, "low": TaskPriority.LOW, "p4": TaskPriority.LOW,
}

STATUS_VALUES: dict[str, TaskStatus] = {
    "a fazer": TaskStatus.TODO, "pendente": TaskStatus.TODO, "nao iniciado": TaskStatus.TODO,
    "nao iniciada": TaskStatus.TODO, "todo": TaskStatus.TODO, "to do": TaskStatus.TODO,
    "aberto": TaskStatus.TODO, "aberta": TaskStatus.TODO, "novo": TaskStatus.TODO, "nova": TaskStatus.TODO,
    "em andamento": TaskStatus.IN_PROGRESS, "andamento": TaskStatus.IN_PROGRESS, "fazendo": TaskStatus.IN_PROGRESS,
    "iniciado": TaskStatus.IN_PROGRESS, "iniciada": TaskStatus.IN_PROGRESS, "em execucao": TaskStatus.IN_PROGRESS,
    "in progress": TaskStatus.IN_PROGRESS, "doing": TaskStatus.IN_PROGRESS,
    "em revisao": TaskStatus.IN_REVIEW, "revisao": TaskStatus.IN_REVIEW, "em aprovacao": TaskStatus.IN_REVIEW,
    "aguardando aprovacao": TaskStatus.IN_REVIEW, "review": TaskStatus.IN_REVIEW, "in review": TaskStatus.IN_REVIEW,
    "bloqueado": TaskStatus.BLOCKED, "bloqueada": TaskStatus.BLOCKED, "impedido": TaskStatus.BLOCKED,
    "travado": TaskStatus.BLOCKED, "blocked": TaskStatus.BLOCKED,
    "concluido": TaskStatus.DONE, "concluida": TaskStatus.DONE, "feito": TaskStatus.DONE, "feita": TaskStatus.DONE,
    "finalizado": TaskStatus.DONE, "finalizada": TaskStatus.DONE, "done": TaskStatus.DONE, "ok": TaskStatus.DONE,
    "entregue": TaskStatus.DONE, "pronto": TaskStatus.DONE,
    "cancelado": TaskStatus.CANCELLED, "cancelada": TaskStatus.CANCELLED, "cancelled": TaskStatus.CANCELLED,
}


def suggest_mapping(headers: list[str]) -> dict[str, str | None]:
    """Return {header: pulse_field | None}. A suggestion only — the user may change everything."""
    scored: list[tuple[float, str, PulseField]] = []
    for header in headers:
        h = norm(header)
        h = re.sub(r"[^a-z0-9 ]", " ", h).strip()
        for field, synonyms in FIELD_SYNONYMS.items():
            best = 0.0
            for syn in synonyms:
                if h == syn:
                    best = max(best, 1.0)
                elif re.search(rf"\b{re.escape(syn)}\b", h):
                    best = max(best, 0.7 if len(syn) > 3 else 0.5)
            if best:
                scored.append((best, header, field))
    mapping: dict[str, str | None] = {h: None for h in headers}
    used_fields: set[str] = set()
    for _score, header, field in sorted(scored, key=lambda x: -x[0]):
        if mapping[header] is None and field not in used_fields:
            mapping[header] = field
            used_fields.add(field)
    return mapping


def _split_list(value: str) -> list[str]:
    return [p.strip() for p in re.split(r"[\n;|]+", value) if p.strip()]


def rows_to_candidates(
    table: TabularData,
    mapping: dict[str, str | None],
    *,
    reference: date,
    date_format: DateFormat,
    sheet_label: str | None,
    max_items: int,
) -> list[CandidateTask]:
    col_for: dict[str, int] = {}
    for idx, header in enumerate(table.headers):
        field = mapping.get(header)
        if field and field in PULSE_FIELDS and field not in col_for:
            col_for[field] = idx

    def cell(cells: list, field: str):
        idx = col_for.get(field)
        return cells[idx] if idx is not None and idx < len(cells) else None

    out: list[CandidateTask] = []
    for row_number, cells in table.rows[:max_items]:
        ref = f"{sheet_label} · Linha {row_number}" if sheet_label else f"Linha {row_number}"
        excerpt = " | ".join(
            f"{table.headers[i]}: {display_cell(v)}" for i, v in enumerate(cells) if display_cell(v)
        )[:1000]
        cand = CandidateTask(source_ref=ref, raw_excerpt=excerpt)

        title_raw = display_cell(cell(cells, "title"))
        if title_raw:
            cand.title = _clean_title(title_raw) or title_raw[:255]
            cand.title_source = FieldSource.EXTRACTED

        desc = display_cell(cell(cells, "description"))
        cand.description = desc or None
        notes = display_cell(cell(cells, "notes"))
        if notes:
            cand.notes.append(notes)

        project = display_cell(cell(cells, "project"))
        cand.project_mention = project or None

        assignee = display_cell(cell(cells, "assignee"))
        if assignee:
            names = [n.strip() for n in re.split(r"[,;/]| e ", assignee) if n.strip()]
            cand.assignee_mention = names[0] if names else None
            cand.participant_mentions = names[1:]

        pr_raw = display_cell(cell(cells, "priority"))
        if pr_raw:
            pr = PRIORITY_VALUES.get(norm(pr_raw))
            if pr:
                cand.priority, cand.priority_source, cand.priority_evidence = pr, FieldSource.EXTRACTED, pr_raw
            else:
                cand.field_issues.append(
                    {"code": "FIELD_UNRECOGNIZED", "field": "priority", "message": f"Prioridade \"{pr_raw}\" não reconhecida."}
                )

        st_raw = display_cell(cell(cells, "status"))
        if st_raw:
            st = STATUS_VALUES.get(norm(st_raw))
            if st:
                cand.status, cand.status_source, cand.status_evidence = st, FieldSource.EXTRACTED, st_raw
            else:
                cand.field_issues.append(
                    {"code": "FIELD_UNRECOGNIZED", "field": "status", "message": f"Status \"{st_raw}\" não reconhecido."}
                )

        for field_name, target in (("due_date", "due"), ("start_date", "start")):
            raw = cell(cells, field_name)
            if raw is None or display_cell(raw) == "":
                continue
            parsed = parse_cell_date(raw, reference, date_format)
            if parsed.value is None:
                cand.field_issues.append(
                    {"code": "DATE_UNRECOGNIZED", "field": f"{target}_date", "message": parsed.note or "Data não reconhecida."}
                )
                continue
            setattr(
                cand,
                target,
                CandidateDate(
                    date=parsed.value,
                    time=parsed.time_value if target == "due" else None,
                    source=parsed.source,
                    evidence=display_cell(raw),
                    note=parsed.note,
                ),
            )

        time_raw = cell(cells, "due_time")
        if time_raw is not None and display_cell(time_raw):
            t_value = None
            if hasattr(time_raw, "hour") and not hasattr(time_raw, "year"):
                t_value = time_raw.replace(second=0, microsecond=0)
            elif hasattr(time_raw, "hour"):
                t_value = time_raw.time().replace(second=0, microsecond=0)
            else:
                found = find_times(display_cell(time_raw))
                t_value = found[0].value if found else None
            if t_value is None:
                cand.field_issues.append(
                    {"code": "FIELD_UNRECOGNIZED", "field": "due_time", "message": f"Horário \"{display_cell(time_raw)}\" não reconhecido."}
                )
            elif cand.due.date is None:
                cand.field_issues.append(
                    {"code": "TIME_WITHOUT_DATE", "field": "due_time", "message": "Horário informado sem data de vencimento."}
                )
            else:
                cand.due.time = t_value

        checklist = display_cell(cell(cells, "checklist"))
        if checklist:
            cand.checklist = [c[:255] for c in _split_list(checklist)][:50]
        labels = display_cell(cell(cells, "labels"))
        if labels:
            cand.label_suggestions = [p.strip() for p in re.split(r"[,;|]", labels) if p.strip()][:10]

        out.append(cand)
    return out
