"""Resolve candidates against the CURRENT organization only, detect duplicates and validate items.

Rules:
- People/projects are only ever looked up among the authenticated organization's
  records. A mention never becomes an association by itself: candidates are listed
  and the user confirms (individually or through an explicit bulk action).
- Users are never created from mentions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from difflib import SequenceMatcher
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import DuplicateDecision, FieldSource, TaskPriority, TaskStatus
from app.domain.deadline import resolve_zoneinfo
from app.models.project import Project
from app.models.task import Task, TaskLabel
from app.repositories.organization import MembershipRepository
from app.schemas.imports import (
    DependencyCandidate,
    DuplicateCandidate,
    FieldProvenance,
    ImportItemData,
    ImportMentions,
    ImportWarning,
    MemberCandidate,
    ProjectCandidate,
)
from app.services.imports.interpretation import CandidateDate, CandidateTask, norm

DUPLICATE_STRONG = 0.92
DUPLICATE_WEAK = 0.80
EXISTING_TASKS_SCAN_LIMIT = 5000


@dataclass
class Member:
    user_id: UUID
    full_name: str
    email: str


@dataclass
class ExistingTask:
    id: UUID
    title: str
    norm_title: str
    project_id: UUID | None
    due_at: datetime | None


@dataclass
class OrgContext:
    organization_id: UUID
    timezone: str
    members: list[Member] = field(default_factory=list)
    projects: dict[UUID, str] = field(default_factory=dict)
    labels: dict[UUID, str] = field(default_factory=dict)
    existing: list[ExistingTask] = field(default_factory=list)

    @property
    def member_ids(self) -> set[UUID]:
        return {m.user_id for m in self.members}


async def load_org_context(session: AsyncSession, organization_id: UUID, timezone: str) -> OrgContext:
    ctx = OrgContext(organization_id=organization_id, timezone=timezone)
    rows = await MembershipRepository(session).list_organization_members(organization_id)
    ctx.members = [Member(u.id, u.full_name, u.email) for u, _ in rows]
    res = await session.execute(
        select(Project.id, Project.name).where(Project.organization_id == organization_id)
    )
    ctx.projects = {pid: name for pid, name in res.all()}
    res = await session.execute(
        select(TaskLabel.id, TaskLabel.name).where(TaskLabel.organization_id == organization_id)
    )
    ctx.labels = {lid: name for lid, name in res.all()}
    res = await session.execute(
        select(Task.id, Task.title, Task.project_id, Task.due_at)
        .where(Task.organization_id == organization_id, Task.status != TaskStatus.CANCELLED.value)
        .order_by(Task.created_at.desc())
        .limit(EXISTING_TASKS_SCAN_LIMIT)
    )
    ctx.existing = [ExistingTask(i, t, norm(t), p, d) for i, t, p, d in res.all()]
    return ctx


# --- Matching ---------------------------------------------------------------------------


def match_members(mention: str | None, ctx: OrgContext) -> list[MemberCandidate]:
    if not mention:
        return []
    m = norm(mention).lstrip("@")
    exact: list[MemberCandidate] = []
    partial: list[MemberCandidate] = []
    for mem in ctx.members:
        full = norm(mem.full_name)
        email = mem.email.lower()
        local = email.split("@", 1)[0]
        tokens = full.split()
        if m in (full, email):
            exact.append(MemberCandidate(user_id=mem.user_id, full_name=mem.full_name, email=mem.email, match="EXACT"))
        elif m == local or (tokens and m == tokens[0]) or m in tokens or (len(m) >= 4 and full.startswith(m)):
            partial.append(MemberCandidate(user_id=mem.user_id, full_name=mem.full_name, email=mem.email, match="PARTIAL"))
    return (exact + partial)[:8]


def match_projects(mention: str | None, ctx: OrgContext) -> list[ProjectCandidate]:
    if not mention:
        return []
    m = norm(mention)
    exact, partial = [], []
    for pid, name in ctx.projects.items():
        n = norm(name)
        if n == m:
            exact.append(ProjectCandidate(id=pid, name=name, match="EXACT"))
        elif len(m) >= 3 and (m in n or n in m or SequenceMatcher(None, m, n).ratio() >= 0.8):
            partial.append(ProjectCandidate(id=pid, name=name, match="PARTIAL"))
    return (exact + partial)[:8]


def match_labels(suggestions: list[str], ctx: OrgContext) -> list[UUID]:
    by_name = {norm(name): lid for lid, name in ctx.labels.items()}
    out: list[UUID] = []
    for s in suggestions:
        lid = by_name.get(norm(s))
        if lid and lid not in out:
            out.append(lid)
    return out


# --- Duplicates -------------------------------------------------------------------------


def _local_date(dt: datetime | None, tz: str) -> date | None:
    if dt is None:
        return None
    from app.domain.deadline import TaskDeadlineService

    return TaskDeadlineService._ensure_utc(dt).astimezone(resolve_zoneinfo(tz)).date()


def find_duplicates(data: ImportItemData, ctx: OrgContext) -> list[DuplicateCandidate]:
    if not data.title:
        return []
    title_n = norm(data.title)
    found: list[DuplicateCandidate] = []
    for t in ctx.existing:
        if not t.norm_title:
            continue
        score = 1.0 if t.norm_title == title_n else SequenceMatcher(None, title_n, t.norm_title).ratio()
        if score < DUPLICATE_WEAK:
            continue
        # Similarity is scoped to the destination project. The same workflow
        # steps are intentionally reused across different projects and must not
        # be treated as duplicates of one another.
        if data.project_id != t.project_id:
            continue

        reasons = ["Mesmo título" if score == 1.0 else f"Título semelhante ({round(score * 100)}%)"]
        reasons.append("Mesmo projeto")
        same_due = data.due_date is not None and data.due_date == _local_date(t.due_at, ctx.timezone)
        if same_due:
            reasons.append("Mesmo prazo")
        found.append(
            DuplicateCandidate(
                task_id=t.id,
                title=t.title,
                due_at=t.due_at,
                project_name=ctx.projects.get(t.project_id) if t.project_id else None,
                score=round(min(1.0, score + (0.04 if same_due else 0)), 2),
                reasons=reasons,
            )
        )
    found.sort(key=lambda d: -d.score)
    return found[:3]


def batch_duplicates(items: list[tuple[int, ImportItemData]]) -> dict[int, list[DuplicateCandidate]]:
    """Duplicates inside the same import (same normalized title + same due date)."""
    seen: dict[tuple[UUID | None, str, date | None], int] = {}
    out: dict[int, list[DuplicateCandidate]] = {}
    for pos, data in items:
        if not data.title:
            continue
        # Identical workflow steps may legitimately appear in different projects.
        key = (data.project_id, norm(data.title), data.due_date)
        if key in seen:
            first = seen[key]
            out.setdefault(pos, []).append(
                DuplicateCandidate(position=first, title=data.title, score=1.0, reasons=["Repetida neste arquivo"])
            )
        else:
            seen[key] = pos
    return out


# --- Candidate -> preview item -----------------------------------------------------------


def _prov(source: FieldSource, evidence: str | None = None, note: str | None = None, alternatives=None) -> dict:
    return FieldProvenance(source=source, evidence=evidence, note=note, alternatives=alternatives or []).model_dump(mode="json")


def _date_prov(d: CandidateDate) -> dict:
    return _prov(d.source if d.date else (d.source if d.source == FieldSource.AMBIGUOUS else FieldSource.MISSING), d.evidence, d.note, d.alternatives)


def build_item(
    cand: CandidateTask, ctx: OrgContext, default_project_id: UUID | None
) -> tuple[ImportItemData, dict, ImportMentions]:
    assignee_candidates = match_members(cand.assignee_mention, ctx)
    project_candidates = match_projects(cand.project_mention, ctx)
    label_ids = match_labels(cand.label_suggestions, ctx)

    description_parts = [p for p in [cand.description, *cand.notes] if p]
    description = "\n\n".join(description_parts)[:5000] or None

    project_id = default_project_id if default_project_id in ctx.projects else None

    data = ImportItemData(
        title=cand.title,
        description=description,
        project_id=project_id,
        assignee_id=None,  # never auto-associated: the user confirms a candidate
        priority=cand.priority or TaskPriority.MEDIUM,
        status=cand.status or TaskStatus.TODO,
        start_date=cand.start.date,
        start_time=cand.start.time,
        due_date=cand.due.date,
        due_time=cand.due.time,
        checklist=cand.checklist,
        label_ids=label_ids,
        depends_on=[],
    )

    provenance = {
        "title": _prov(cand.title_source if cand.title else FieldSource.MISSING, cand.raw_excerpt[:200] if cand.raw_excerpt and cand.title else None),
        "description": _prov(FieldSource.EXTRACTED if description else FieldSource.MISSING),
        "project_id": _prov(
            FieldSource.USER if project_id else FieldSource.MISSING,
            None,
            "Projeto de destino escolhido na importação." if project_id else None,
        ),
        "assignee_id": _prov(FieldSource.MISSING, cand.assignee_mention),
        "priority": _prov(
            cand.priority_source if cand.priority else FieldSource.MISSING,
            cand.priority_evidence,
            cand.priority_note or (None if cand.priority else "Não informada; padrão Média aplicado."),
        ),
        "status": _prov(
            cand.status_source if cand.status else FieldSource.MISSING,
            cand.status_evidence,
            cand.status_note or (None if cand.status else "Não informado; padrão A fazer aplicado."),
        ),
        "due_date": _date_prov(cand.due),
        "due_time": _prov(FieldSource.EXTRACTED if cand.due.time else FieldSource.MISSING, cand.due.evidence if cand.due.time else None),
        "start_date": _date_prov(cand.start),
        "checklist": _prov(FieldSource.EXTRACTED if cand.checklist else FieldSource.MISSING),
        "label_ids": _prov(FieldSource.SUGGESTED if label_ids else FieldSource.MISSING),
    }

    mentions = ImportMentions(
        assignee_mention=cand.assignee_mention,
        participant_mentions=cand.participant_mentions,
        project_mention=cand.project_mention,
        label_suggestions=cand.label_suggestions,
        dependency_mentions=cand.dependency_mentions,
        assignee_candidates=assignee_candidates,
        project_candidates=project_candidates,
        notes=[],
        field_issues=cand.field_issues,
    )
    return data, provenance, mentions


def link_dependency_candidates(items: list[tuple[int, ImportItemData, ImportMentions]]) -> None:
    """Point dependency mentions to other items of the same batch (suggestion only)."""
    for pos, _data, mentions in items:
        cands: list[DependencyCandidate] = []
        for mention in mentions.dependency_mentions:
            best: tuple[float, int, str] | None = None
            for other_pos, other_data, _ in items:
                if other_pos == pos or not other_data.title:
                    continue
                score = SequenceMatcher(None, norm(mention), norm(other_data.title)).ratio()
                if norm(other_data.title) in norm(mention) or norm(mention) in norm(other_data.title):
                    score = max(score, 0.9)
                if score >= 0.6 and (best is None or score > best[0]):
                    best = (score, other_pos, other_data.title)
            if best and all(c.position != best[1] for c in cands):
                cands.append(DependencyCandidate(position=best[1], title=best[2]))
        mentions.dependency_candidates = cands


# --- Validation -------------------------------------------------------------------------


def validate_item(
    data: ImportItemData,
    provenance: dict,
    mentions: ImportMentions,
    duplicates: list[DuplicateCandidate],
    duplicate_decision: str | None,
    ctx: OrgContext,
    positions: set[int],
    position: int,
    reference: date,
) -> list[ImportWarning]:
    w: list[ImportWarning] = []

    def add(code: str, severity: str, message: str, field_name: str | None = None) -> None:
        w.append(ImportWarning(code=code, severity=severity, field=field_name, message=message))  # type: ignore[arg-type]

    if not data.title or len(data.title.strip()) < 2:
        add("TITLE_MISSING", "error", "Informe um título para a tarefa.", "title")

    for key, label in (("due_date", "vencimento"), ("start_date", "início")):
        prov = provenance.get(key) or {}
        if prov.get("source") == FieldSource.AMBIGUOUS.value:
            add(
                "DATE_AMBIGUOUS",
                "error",
                prov.get("note") or f"A data de {label} é ambígua. Confirme ou corrija.",
                key,
            )
        elif prov.get("source") == FieldSource.INFERRED.value and getattr(data, key):
            add("DATE_INFERRED", "info", prov.get("note") or f"Data de {label} interpretada. Confira.", key)

    if data.start_date and data.due_date and data.start_date > data.due_date:
        add("INVALID_DATE_RANGE", "error", "A data de início é posterior ao vencimento.", "start_date")
    if data.due_date and data.due_date < reference and data.status not in (TaskStatus.DONE, TaskStatus.CANCELLED):
        add("DUE_IN_PAST", "warning", "O vencimento já passou; a tarefa será criada como atrasada.", "due_date")
    if data.due_time and not data.due_date:
        add("TIME_WITHOUT_DATE", "error", "Há um horário sem data de vencimento.", "due_time")

    if data.project_id is not None and data.project_id not in ctx.projects:
        add("PROJECT_INVALID", "error", "O projeto selecionado não existe nesta organização.", "project_id")
    elif data.project_id is None and mentions.project_mention:
        if mentions.project_candidates:
            add("PROJECT_UNCONFIRMED", "warning", f"Projeto mencionado: \"{mentions.project_mention}\". Confirme o projeto.", "project_id")
        else:
            add("PROJECT_NOT_FOUND", "warning", f"Projeto \"{mentions.project_mention}\" não encontrado. A tarefa ficará sem projeto.", "project_id")

    if data.assignee_id is not None and data.assignee_id not in ctx.member_ids:
        add("ASSIGNEE_INVALID", "error", "O responsável selecionado não é membro ativo desta organização.", "assignee_id")
    elif data.assignee_id is None and mentions.assignee_mention:
        if mentions.assignee_candidates:
            many = len(mentions.assignee_candidates) > 1
            add(
                "ASSIGNEE_UNCONFIRMED",
                "warning",
                (f"\"{mentions.assignee_mention}\" corresponde a mais de uma pessoa. Selecione o responsável."
                 if many else f"Confirme se \"{mentions.assignee_mention}\" é {mentions.assignee_candidates[0].full_name}."),
                "assignee_id",
            )
        else:
            add(
                "ASSIGNEE_NOT_FOUND",
                "warning",
                f"\"{mentions.assignee_mention}\" não é membro da organização. A tarefa ficará sem responsável.",
                "assignee_id",
            )

    for lid in data.label_ids:
        if lid not in ctx.labels:
            add("LABEL_INVALID", "error", "Uma etiqueta selecionada não existe nesta organização.", "label_ids")
            break

    for dep in data.depends_on:
        if dep == position or dep not in positions:
            add("DEPENDENCY_INVALID", "error", "Dependência inválida.", "depends_on")
            break
    if mentions.dependency_mentions and not data.depends_on:
        add(
            "DEPENDENCY_UNCONFIRMED",
            "warning",
            "Possível dependência mencionada (\"" + mentions.dependency_mentions[0] + "\"). Confirme se deseja vinculá-la.",
            "depends_on",
        )

    prio = provenance.get("priority") or {}
    if prio.get("source") == FieldSource.SUGGESTED.value:
        add("PRIORITY_SUGGESTED", "info", prio.get("note") or "Prioridade sugerida. Confirme.", "priority")
    stat = provenance.get("status") or {}
    if stat.get("source") == FieldSource.INFERRED.value:
        add("STATUS_INFERRED", "info", stat.get("note") or "Status inferido. Confirme.", "status")

    for issue in mentions.field_issues:
        f = issue.get("field")
        if f == "due_time" and data.due_time:
            continue
        if f in ("due_date",) and data.due_date:
            continue
        add(issue.get("code", "FIELD_UNRECOGNIZED"), "warning", issue.get("message", "Campo não reconhecido."), f)

    if duplicates and duplicate_decision is None:
        add(
            "DUPLICATE_REVIEW_REQUIRED",
            "error",
            "Possível duplicidade encontrada. Escolha importar mesmo assim ou descartar o item.",
            "title",
        )
    elif duplicates and duplicate_decision == DuplicateDecision.IMPORT_ANYWAY.value:
        add("DUPLICATE_ACCEPTED", "info", "Duplicidade revisada: será importada mesmo assim.", "title")

    return w


def has_blocking(warnings: list[ImportWarning] | list[dict]) -> bool:
    for x in warnings:
        sev = x.severity if isinstance(x, ImportWarning) else x.get("severity")
        if sev == "error":
            return True
    return False
