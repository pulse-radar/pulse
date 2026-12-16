"""Cronogramas IDECAN/IDIB (Repositório IDECAN no Drive) → um projeto por certame, uma tarefa por etapa.

Fonte preferida: `cronogramas.json` (todas as etapas de todos os editais):

    {"geradoEm": "...", "editais": [{"id": "E90333b8e", "b": "IDECAN", "o": "Câmara de Petrolina-PE",
      "e": "Concurso público 2026", "g": "Inscrições", "s": "Em andamento",
      "up": "Edital 02-2026 - 1ª retificação ...", "upd": "08/12/2026",
      "et": [["Publicação do edital de abertura", "2026-11-06", "2026-11-06", "Publicação"], ...]}]}

Também aceita o boletim diário `alertas_2026.csv` (id,tipo,data,quando,edital_id,banca,orgao,edital,descricao,natureza).

Regras:
- padrão (antecedência 0): assim que um cronograma novo ou retificado aparece no arquivo, TODAS as etapas
  futuras viram tarefas; com antecedência N, a etapa só vira tarefa quando começa em até N dias (7 = o boletim);
- vence no último dia da etapa (início guardado em "início"); sem responsável; etiquetas da banca e da natureza;
- retificação mudou a data ou o texto → a tarefa acompanha; etapa removida do cronograma → tarefa cancelada;
- tarefa concluída ou apagada no PULSE nunca é reaberta/recriada.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import PulseError
from app.domain.deadline import TaskDeadlineService, resolve_zoneinfo
from app.domain.enums import TaskStatus
from app.integrations.google.client import GoogleApi
from app.models.capture import CaptureConnection, CaptureEvent
from app.models.project import Project
from app.models.task import Task, TaskLabel
from app.schemas.project import ProjectCreate
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.capture.ingest import Workspace, workspace_of

logger = logging.getLogger("pulse.capture.cronograma")

SOURCE = "CRONOGRAMA"
CERTAME = "CERTAME"
RULES_VERSION = "r3"  # r2: title without the órgão; r3: banca in the project name
MAX_TASKS_PER_SYNC = 300  # a big first import continues on the next tick (every minute)
BANCA_COLORS = {"IDECAN": "#2563EB", "IDIB": "#059669"}
NATUREZA_COLORS = {
    "Publicação": "#6366F1", "Preliminar": "#F59E0B", "Definitivo": "#10B981", "Convocação": "#EC4899",
    "Comunicado": "#64748B", "Etapa": "#0EA5E9",
}
_PERIOD = re.compile(r"\s*\((\d{2}/\d{2}/\d{4})\s+a\s+(\d{2}/\d{2}/\d{4})\)\s*$")
SHEET = "application/vnd.google-apps.spreadsheet"


@dataclass
class Stage:
    edital_id: str
    banca: str
    orgao: str
    edital: str
    atividade: str
    inicio: date
    fim: date
    natureza: str = ""
    fase: str = ""
    situacao: str = ""
    ultima_publicacao: str = ""
    key: str = ""


def _fold(value: str) -> str:
    s = unicodedata.normalize("NFD", value.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _date(value) -> date | None:
    if not value:
        return None
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _assign_keys(stages: list[Stage]) -> list[Stage]:
    """Stable id per stage: edital + normalized activity (+ occurrence when repeated)."""
    seen: dict[str, int] = {}
    for st in stages:
        base = f"{st.edital_id}:{hashlib.sha1(_fold(st.atividade).encode()).hexdigest()[:16]}"
        seen[base] = seen.get(base, 0) + 1
        st.key = base if seen[base] == 1 else f"{base}#{seen[base]}"
    return stages


def parse_json(raw: bytes) -> list[Stage]:
    data = json.loads(raw.decode("utf-8-sig"))
    editais = data.get("editais") if isinstance(data, dict) else data
    stages: list[Stage] = []
    for ed in editais or []:
        if not isinstance(ed, dict) or not ed.get("id"):
            continue
        common = dict(
            edital_id=str(ed["id"])[:60], banca=str(ed.get("b") or ed.get("banca") or "").strip(),
            orgao=str(ed.get("o") or ed.get("orgao") or "").strip(), edital=str(ed.get("e") or ed.get("edital") or "").strip(),
            fase=str(ed.get("g") or ed.get("fase") or ""), situacao=str(ed.get("s") or ed.get("status") or ""),
            ultima_publicacao=" — ".join(x for x in (str(ed.get("up") or ""), str(ed.get("upd") or "")) if x),
        )
        group: list[Stage] = []
        for et in ed.get("et") or ed.get("etapas") or []:
            if isinstance(et, dict):
                atividade, ini, fim, nat = et.get("atividade"), et.get("inicio"), et.get("fim"), et.get("natureza")
            elif isinstance(et, (list, tuple)) and et:
                atividade, ini, fim, nat = (list(et) + [None, None, None])[:4]
            else:
                continue
            start, end = _date(ini), _date(fim)
            start, end = start or end, end or start
            if not atividade or start is None:
                continue
            group.append(Stage(atividade=str(atividade).strip(), inicio=start, fim=max(start, end),
                               natureza=str(nat or "").strip(), **common))
        stages.extend(_assign_keys(group))
    return stages


def parse_alertas_csv(raw: bytes) -> list[Stage]:
    text = raw.decode("utf-8-sig", errors="replace").replace("\\_", "_")
    reader = csv.DictReader(io.StringIO(text))
    by_edital: dict[str, list[Stage]] = {}
    for row in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        if not row.get("edital_id") or not row.get("descricao"):
            continue
        if row.get("tipo", "").lower().startswith("publicada"):
            continue  # already published today (not a scheduled stage)
        desc = row["descricao"]
        m = _PERIOD.search(desc)
        start = end = _date(row.get("data"))
        if m:
            desc = desc[: m.start()].strip()
            start, end = _date(m.group(1)) or start, _date(m.group(2)) or end
        if start is None:
            continue
        by_edital.setdefault(row["edital_id"], []).append(Stage(
            edital_id=row["edital_id"][:60], banca=row.get("banca", ""), orgao=row.get("orgao", ""),
            edital=row.get("edital", ""), atividade=desc, inicio=start, fim=max(start, end or start),
            natureza=row.get("natureza", ""),
        ))
    out: list[Stage] = []
    for group in by_edital.values():
        out.extend(_assign_keys(group))
    return out


def parse_schedule(raw: bytes) -> list[Stage]:
    head = raw.lstrip()[:1]
    if head in (b"{", b"["):
        return parse_json(raw)
    return parse_alertas_csv(raw)


def _fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _title(st: Stage) -> str:
    # The certame is the task's project ("Prefeitura de Cruzeta-RN – Ed. 01/2026"): the title is just the stage.
    return st.atividade[:255].ljust(2, ".")


def _description(st: Stage, link: str | None) -> str:
    period = _fmt(st.inicio) if st.inicio == st.fim else f"{_fmt(st.inicio)} a {_fmt(st.fim)}"
    lines = [
        f"Certame: {st.orgao} – {st.edital}" + (f" ({st.banca})" if st.banca else ""),
        f"Etapa: {st.atividade}",
        f"Período: {period}" + (f" · {st.natureza}" if st.natureza else ""),
    ]
    if st.fase or st.situacao:
        lines.append(f"Fase do certame: {st.fase or '—'}" + (f" · {st.situacao}" if st.situacao else ""))
    if st.ultima_publicacao:
        lines.append(f"Última publicação: {st.ultima_publicacao}")
    lines += ["", "📥 Capturada automaticamente — Cronogramas IDECAN/IDIB"]
    if link:
        lines.append(link)
    return "\n".join(lines)[:5000]


def project_name(st: Stage) -> str:
    """'IDIB · Prefeitura de Cruzeta-RN – Ed. 01/2026': the banca shows on every task card via its project."""
    base = f"{st.orgao} – {st.edital}".strip(" –")
    name = f"{st.banca.upper()} · {base}" if st.banca else base
    return name[:160].ljust(2, ".")


def _fingerprint(st: Stage) -> str:
    return hashlib.sha256(f"{_title(st)}|{st.inicio}|{st.fim}|{st.natureza}".encode()).hexdigest()


class CronogramaSync:
    def __init__(self, session: AsyncSession, conn: CaptureConnection, ws: Workspace, link: str | None) -> None:
        from app.services.project import ProjectService
        from app.services.task import TaskService

        self.session, self.conn, self.ws, self.link = session, conn, ws, link
        self.tasks = TaskService(session, ws.organization_id, timezone_name=ws.timezone)
        self.projects = ProjectService(session, ws.organization_id)
        self._labels: dict[str, UUID] = {}
        self._events: dict[tuple[str, str], CaptureEvent] = {}
        self.stats = {"created": 0, "updated": 0, "cancelled": 0, "projects": 0}

    async def _load_events(self) -> None:
        rows = (
            await self.session.execute(
                select(CaptureEvent).where(
                    CaptureEvent.connection_id == self.conn.id, CaptureEvent.source.in_([SOURCE, CERTAME])
                )
            )
        ).scalars()
        self._events = {(e.source, e.external_id): e for e in rows}

    async def _label(self, name: str, color: str) -> UUID:
        name = name.strip()[:64]
        if name in self._labels:
            return self._labels[name]
        label = await self.session.scalar(
            select(TaskLabel).where(TaskLabel.organization_id == self.ws.organization_id, TaskLabel.name == name)
        )
        if label is None:
            label = TaskLabel(organization_id=self.ws.organization_id, name=name, color=color)
            self.session.add(label)
            await self.session.flush()
        self._labels[name] = label.id
        return label.id

    async def _project(self, st: Stage) -> UUID | None:
        ev = self._events.get((CERTAME, st.edital_id))
        if ev is not None:
            if ev.project_id and await self.session.get(Project, ev.project_id) is not None:
                return ev.project_id
            return None  # the project was deleted in PULSE: respect it
        name = project_name(st)
        created = await self.projects.create_project(
            ProjectCreate(
                name=name,
                description=f"Cronograma do certame {st.edital_id} ({st.banca}), mantido pela captura automática.",
                color=BANCA_COLORS.get(st.banca.upper(), "#6366F1"),
            ),
            actor_id=self.conn.user_id,
        )
        ev = CaptureEvent(
            organization_id=self.ws.organization_id, connection_id=self.conn.id, source=CERTAME,
            external_id=st.edital_id, title=name[:255], status="CREATED", project_id=created.id, link=self.link,
        )
        self.session.add(ev)
        await self.session.flush()
        self._events[(CERTAME, st.edital_id)] = ev
        self.stats["projects"] += 1
        return created.id

    async def _rename_projects(self, stages: list[Stage]) -> None:
        """Keep auto-created project names current (e.g. banca added); never touch a name a person changed."""
        from app.schemas.project import ProjectUpdate

        done: set[str] = set()
        for st in stages:
            if st.edital_id in done:
                continue
            done.add(st.edital_id)
            ev = self._events.get((CERTAME, st.edital_id))
            if ev is None or not ev.project_id:
                continue
            project = await self.session.get(Project, ev.project_id)
            wanted = project_name(st)
            if project is None or project.name == wanted or project.name != (ev.title or "")[:160]:
                continue
            try:
                async with self.session.begin_nested():
                    await self.projects.update_project(project.id, ProjectUpdate(name=wanted), self.conn.user_id)
                ev.title = wanted
                self.stats["renamed"] = self.stats.get("renamed", 0) + 1
            except PulseError as exc:
                logger.info("Cronograma: project %s not renamed (%s)", project.id, exc.code)

    def _due(self, d: date) -> datetime:
        return TaskDeadlineService.to_storage_utc(d, None, self.ws.timezone)[0]

    async def _update(self, task_id: UUID, payload: TaskUpdate) -> bool:
        try:
            async with self.session.begin_nested():
                await self.tasks.update_task(task_id, payload, self.conn.user_id, self.ws.role)
            return True
        except PulseError as exc:
            logger.info("Cronograma: task %s not updated (%s)", task_id, exc.code)
            return False

    async def apply(self, stages: list[Stage], today: date, horizon_days: int, *, complete: bool = True,
                    budget: int | None = None) -> dict:
        budget = MAX_TASKS_PER_SYNC if budget is None else budget
        await self._load_events()
        await self._rename_projects(stages)
        window_end = date.max if horizon_days <= 0 else today + timedelta(days=horizon_days)
        seen_editais = {st.edital_id for st in stages}
        seen_keys: set[str] = set()
        for st in stages:
            seen_keys.add(st.key)
            ev = self._events.get((SOURCE, st.key))
            fp = _fingerprint(st)
            if ev is not None:
                task = await self.session.get(Task, ev.task_id) if ev.task_id else None
                if task is None or task.status in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
                    continue  # deleted or finished in PULSE: never brought back
                if ev.fingerprint != fp:
                    ok = await self._update(task.id, TaskUpdate(
                        title=_title(st), description=_description(st, self.link),
                        start_at=self._due(st.inicio) if st.inicio != st.fim else None,
                        clear_start_at=st.inicio == st.fim, due_at=self._due(st.fim), due_has_time=False,
                    ))
                    if ok:
                        ev.fingerprint, ev.title, ev.status = fp, _title(st), "UPDATED"
                        self.stats["updated"] += 1
                continue
            if st.fim < today or st.inicio > window_end:
                continue  # already over, or later than the chosen horizon
            if budget <= 0:
                self.stats["pending"] = self.stats.get("pending", 0) + 1
                continue
            label_ids = []
            if st.banca:
                label_ids.append(await self._label(st.banca, BANCA_COLORS.get(st.banca.upper(), "#6366F1")))
            if st.natureza:
                label_ids.append(await self._label(st.natureza, NATUREZA_COLORS.get(st.natureza, "#64748B")))
            try:
                async with self.session.begin_nested():
                    project_id = await self._project(st)
                    created = await self.tasks.create_task(
                        TaskCreate(
                            title=_title(st), description=_description(st, self.link), project_id=project_id,
                            start_at=self._due(st.inicio) if st.inicio != st.fim else None,
                            due_at=self._due(st.fim), due_has_time=False, label_ids=label_ids,
                        ),
                        actor_id=self.conn.user_id,
                    )
                    ev = CaptureEvent(
                        organization_id=self.ws.organization_id, connection_id=self.conn.id, source=SOURCE,
                        external_id=st.key[:255], fingerprint=fp, title=_title(st), link=self.link, status="CREATED",
                        task_id=created.id, project_id=project_id, tasks_created=1,
                    )
                    self.session.add(ev)
                    await self.session.flush()
                self._events[(SOURCE, st.key)] = ev
                self.stats["created"] += 1
                budget -= 1
            except (IntegrityError, PulseError) as exc:
                logger.info("Cronograma: stage %s not created (%s)", st.key, type(exc).__name__)

        # Stages that disappeared from a certame still in the file (retificação removed them).
        # Only the full cronogramas.json can say that: the bulletin shows just a 7-day window.
        for (source, key), ev in (list(self._events.items()) if complete else []):
            if source != SOURCE or key in seen_keys or key.split(":", 1)[0] not in seen_editais or not ev.task_id:
                continue
            task = await self.session.get(Task, ev.task_id)
            if task is None or task.status in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
                continue
            due = task.due_at if task.due_at is None or task.due_at.tzinfo else task.due_at.replace(tzinfo=UTC)
            if due is not None and due.astimezone(resolve_zoneinfo(self.ws.timezone)).date() < today:
                continue  # past stage: leave it to the team
            if await self._update(task.id, TaskUpdate(status=TaskStatus.CANCELLED)):
                ev.status = "CANCELLED"
                self.stats["cancelled"] += 1
        return self.stats


async def _download(api: GoogleApi, meta: dict, settings: Settings) -> bytes:
    if meta.get("mimeType") == SHEET:
        return (await api.drive_export_text(meta["id"], "text/csv")).encode()
    return await api.drive_download(meta["id"], max(settings.import_max_file_bytes, 20 * 1024 * 1024))


async def sync_cronograma(session: AsyncSession, conn: CaptureConnection, api: GoogleApi, settings: Settings,
                          *, force: bool = False, budget: int | None = None) -> int:
    if not conn.cronograma_file_id:
        return 0
    ws = await workspace_of(session, conn)
    if ws is None:
        return 0
    meta = await api.drive_file(conn.cronograma_file_id)
    # RULES_VERSION changes whenever task titles/fields are built differently: existing tasks get updated once.
    version = f"{RULES_VERSION}:{meta.get('modifiedTime') or meta.get('version') or ''}"
    today = datetime.now(resolve_zoneinfo(ws.timezone)).date()
    if not force and version and version == conn.cronograma_version and conn.cronograma_synced_on == today:
        return 0  # nothing new in the file and the window already moved today
    raw = await _download(api, meta, settings)
    complete = raw.lstrip()[:1] in (b"{", b"[")
    stages = parse_schedule(raw)
    if not stages:
        raise ValueError("Não encontrei etapas no arquivo de cronogramas. Confira se é o cronogramas.json ou o alertas_2026.csv.")
    link = meta.get("webViewLink") or f"https://drive.google.com/file/d/{conn.cronograma_file_id}/view"
    stats = await CronogramaSync(session, conn, ws, link).apply(
        stages, today, conn.cronograma_horizon_days, complete=complete, budget=MAX_TASKS_PER_SYNC if budget is None else budget
    )
    if stats.get("pending"):
        conn.cronograma_version = None  # more stages to create: the next sync continues
    else:
        conn.cronograma_version, conn.cronograma_synced_on = version, today
    conn.cronograma_file_name = meta.get("name") or conn.cronograma_file_name
    logger.info("Cronograma sync for %s: %s", conn.id, stats)
    return stats["created"] + stats["updated"] + stats["cancelled"]
