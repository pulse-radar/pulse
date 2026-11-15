"""Smart Import application service (API side).

Tasks are created ONLY in `confirm()`, after explicit human confirmation, through
the existing TaskService (validation, reminders, notifications and audit reused).
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, date, datetime, time
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, NotFoundError, PulseError
from app.core.redis import redis_manager
from app.domain.deadline import TaskDeadlineService, resolve_zoneinfo
from app.domain.enums import (
    DuplicateDecision,
    FieldSource,
    ImportItemResult,
    ImportSourceType,
    ImportStatus,
    MembershipRole,
)
from app.integrations.ai import get_import_ai_provider
from app.integrations.storage.base import StorageProvider
from app.models.imports import ImportItem, ImportJob
from app.models.project import Project
from app.repositories.audit import ActivityLogRepository
from app.schemas.imports import (
    DuplicateCandidate,
    FieldProvenance,
    ImportAnalyzeRequest,
    ImportBulkUpdate,
    ImportCapabilitiesResponse,
    ImportConfirmItemResult,
    ImportConfirmResponse,
    ImportItemData,
    ImportItemResponse,
    ImportItemsResponse,
    ImportItemUpdate,
    ImportJobResponse,
    ImportMentions,
    ImportSummary,
    ImportTextRequest,
    ImportWarning,
    SheetPreviewResponse,
)
from app.schemas.task import ChecklistItemCreate, TaskCreate
from app.services.imports.errors import ImportError_
from app.services.imports.extractors import TextExtractor
from app.services.imports.mapping import PULSE_FIELDS
from app.services.imports.processing import (
    delete_original,
    refresh_job_status,
    revalidate_items,
)
from app.services.imports.resolver import has_blocking, load_org_context
from app.services.imports.validation import validate_upload
from app.services.task import TaskService

logger = logging.getLogger("pulse.imports.service")

EDITABLE = (ImportStatus.REVIEW_REQUIRED.value, ImportStatus.READY_TO_IMPORT.value)
PULSE_FIELD_LABELS = {
    "title": "Título", "description": "Descrição", "project": "Projeto", "assignee": "Responsável",
    "priority": "Prioridade", "status": "Status", "start_date": "Início", "due_date": "Vencimento",
    "due_time": "Horário", "checklist": "Checklist", "labels": "Etiquetas", "notes": "Observações",
}
TRACKED_FIELDS = (
    "title", "description", "project_id", "assignee_id", "priority", "status",
    "start_date", "start_time", "due_date", "due_time", "checklist", "label_ids", "depends_on",
)


def _now() -> datetime:
    return datetime.now(UTC)


class ImportService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: str,
        timezone_name: str,
        storage: StorageProvider,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.user_id = user_id
        self.role = role
        self.timezone_name = timezone_name
        self.storage = storage
        self.settings = settings or get_settings()
        self.audit = ActivityLogRepository(session, organization_id)

    # ------------------------------------------------------------------ helpers

    def _local_today(self) -> date:
        return datetime.now(resolve_zoneinfo(self.timezone_name)).date()

    async def _get_job(self, job_id: UUID, *, for_update: bool = False) -> ImportJob:
        stmt = select(ImportJob).where(
            ImportJob.id == job_id, ImportJob.organization_id == self.organization_id
        )
        if self.role not in (MembershipRole.OWNER.value, MembershipRole.ADMIN.value):
            stmt = stmt.where(ImportJob.created_by == self.user_id)
        if for_update and self.session.bind is not None and self.session.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        job = (await self.session.execute(stmt)).scalar_one_or_none()
        if job is None:
            raise NotFoundError(code="IMPORT_NOT_FOUND", message="Importação não encontrada.")
        return job

    async def _items(self, job: ImportJob) -> list[ImportItem]:
        res = await self.session.execute(
            select(ImportItem)
            .where(ImportItem.job_id == job.id, ImportItem.organization_id == self.organization_id)
            .order_by(ImportItem.position.asc())
        )
        return list(res.scalars().all())

    async def _validate_project(self, project_id: UUID | None) -> None:
        if project_id is None:
            return
        res = await self.session.execute(
            select(Project.id).where(Project.id == project_id, Project.organization_id == self.organization_id)
        )
        if res.scalar_one_or_none() is None:
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Projeto não encontrado nesta organização.")

    async def _enforce_limits(self) -> None:
        count = (
            await self.session.execute(
                select(func.count(ImportJob.id)).where(
                    ImportJob.organization_id == self.organization_id,
                    ImportJob.created_by == self.user_id,
                    ImportJob.status.in_([ImportStatus.UPLOADED.value, ImportStatus.PROCESSING.value, ImportStatus.CONFIGURATION_REQUIRED.value]),
                )
            )
        ).scalar_one()
        if count >= self.settings.import_max_active_jobs_per_user:
            raise PulseError(
                code="IMPORT_TOO_MANY_ACTIVE",
                message="Você já tem importações em andamento. Conclua ou cancele uma delas antes de iniciar outra.",
                status_code=429,
            )
        hits = await redis_manager.incr_window(
            f"pulse:imports:rl:{self.organization_id}:{self.user_id}", 3600
        )
        if hits is not None and hits > self.settings.import_rate_limit_per_hour:
            raise PulseError(
                code="IMPORT_RATE_LIMITED",
                message="Limite de importações por hora atingido. Tente novamente mais tarde.",
                status_code=429,
            )

    async def _find_equivalent(self, sha: str) -> ImportJob | None:
        res = await self.session.execute(
            select(ImportJob)
            .where(
                ImportJob.organization_id == self.organization_id,
                ImportJob.created_by == self.user_id,
                ImportJob.file_sha256 == sha,
                ImportJob.status.in_(
                    [ImportStatus.UPLOADED.value, ImportStatus.PROCESSING.value, ImportStatus.CONFIGURATION_REQUIRED.value,
                     ImportStatus.REVIEW_REQUIRED.value, ImportStatus.READY_TO_IMPORT.value]
                ),
            )
            .order_by(ImportJob.created_at.desc())
            .limit(1)
        )
        return res.scalar_one_or_none()

    # ------------------------------------------------------------------ capabilities

    def capabilities(self) -> ImportCapabilitiesResponse:
        s = self.settings
        provider = get_import_ai_provider(s)
        return ImportCapabilitiesResponse(
            formats=[
                {"type": "XLSX", "extensions": [".xlsx"], "label": "Planilha Excel (.xlsx)"},
                {"type": "CSV", "extensions": [".csv"], "label": "CSV"},
                {"type": "PDF", "extensions": [".pdf"], "label": "PDF com texto selecionável"},
                {"type": "TEXT", "extensions": [], "label": "Texto colado"},
            ],
            max_file_mb=round(s.import_max_file_bytes / (1024 * 1024), 1),
            max_text_chars=s.import_max_text_chars,
            max_rows=s.import_max_rows,
            max_items=s.import_max_items,
            max_pdf_pages=s.import_max_pdf_pages,
            interpreter="external-ai" if provider else "local-heuristic",
            uses_external_ai=bool(provider and provider.is_external),
            ai_provider=provider.name if provider else None,
            ai_model=provider.model if provider else None,
            pulse_fields=[{"key": k, "label": PULSE_FIELD_LABELS[k]} for k in PULSE_FIELDS],
            retention={
                "file_hours": s.import_file_retention_hours,
                "data_days": s.import_data_retention_days,
                "history_days": s.import_history_retention_days,
            },
        )

    # ------------------------------------------------------------------ creation

    async def create_from_upload(
        self, filename: str | None, content: bytes, default_project_id: UUID | None
    ) -> ImportJobResponse:
        validated = validate_upload(filename, content, self.settings)
        await self._validate_project(default_project_id)
        sha = hashlib.sha256(content).hexdigest()
        existing = await self._find_equivalent(sha)
        if existing is not None:
            resp = await self.job_response(existing)
            resp.reused = True
            return resp
        await self._enforce_limits()

        job_id = uuid4()
        key = f"imports/{self.organization_id}/{job_id}/original.bin"
        await self.storage.put_object(key, content, validated.mime)
        is_tabular = validated.source_type in (ImportSourceType.XLSX, ImportSourceType.CSV)
        job = ImportJob(
            id=job_id,
            organization_id=self.organization_id,
            created_by=self.user_id,
            source_type=validated.source_type.value,
            status=(ImportStatus.UPLOADED if is_tabular else ImportStatus.PROCESSING).value,
            original_filename=validated.safe_name,
            detected_mime=validated.mime,
            file_size_bytes=validated.size,
            file_sha256=sha,
            storage_key=key,
            default_project_id=default_project_id,
            reference_date=self._local_today(),
            timezone=self.timezone_name,
            options_json={},
            max_attempts=self.settings.import_max_attempts,
        )
        self.session.add(job)
        await self.session.flush()
        await self.audit.record(
            actor_id=self.user_id,
            entity_type="IMPORT_JOB",
            entity_id=job.id,
            action="IMPORT_CREATED",
            metadata_json={"source_type": job.source_type, "size_bytes": validated.size},
        )
        return await self.job_response(job)

    async def create_from_text(self, payload: ImportTextRequest) -> ImportJobResponse:
        doc = TextExtractor(self.settings).extract(payload.text)
        await self._validate_project(payload.default_project_id)
        text = doc.full_text
        reference = payload.reference_date or self._local_today()
        sha = hashlib.sha256(f"{reference.isoformat()}\n{text}".encode()).hexdigest()
        existing = await self._find_equivalent(sha)
        if existing is not None:
            resp = await self.job_response(existing)
            resp.reused = True
            return resp
        await self._enforce_limits()
        job = ImportJob(
            organization_id=self.organization_id,
            created_by=self.user_id,
            source_type=ImportSourceType.TEXT.value,
            status=ImportStatus.PROCESSING.value,
            file_size_bytes=len(text.encode()),
            file_sha256=sha,
            default_project_id=payload.default_project_id,
            reference_date=reference,
            timezone=self.timezone_name,
            source_text=text,
            extraction_meta_json={"blocks": [{"ref": "Texto", "start": 0, "end": len(text)}]},
            options_json={},
            max_attempts=self.settings.import_max_attempts,
        )
        self.session.add(job)
        await self.session.flush()
        await self.audit.record(
            actor_id=self.user_id,
            entity_type="IMPORT_JOB",
            entity_id=job.id,
            action="IMPORT_CREATED",
            metadata_json={"source_type": "TEXT", "chars": len(text)},
        )
        return await self.job_response(job)

    # ------------------------------------------------------------------ read

    async def job_response(self, job: ImportJob) -> ImportJobResponse:
        meta = job.extraction_meta_json or {}
        sheets = [SheetPreviewResponse.model_validate(s) for s in meta.get("sheets", [])]
        return ImportJobResponse(
            id=job.id,
            source_type=ImportSourceType(job.source_type),
            status=ImportStatus(job.status),
            original_filename=job.original_filename,
            file_size_bytes=job.file_size_bytes,
            default_project_id=job.default_project_id,
            reference_date=job.reference_date,
            timezone=job.timezone,
            interpreter=job.interpreter,
            uses_external_ai=bool(job.interpreter and job.interpreter.startswith("anthropic")),
            sheets=sheets,
            encoding=meta.get("encoding"),
            delimiter=meta.get("delimiter"),
            page_count=meta.get("page_count"),
            options=job.options_json,
            warnings=list(job.warnings_json or []),
            error_code=job.error_code,
            error_message=job.error_message,
            attempts=job.attempts,
            result=job.result_json,
            created_at=job.created_at,
            updated_at=job.updated_at,
            analyzed_at=job.analyzed_at,
            completed_at=job.completed_at,
        )

    async def get(self, job_id: UUID) -> ImportJobResponse:
        return await self.job_response(await self._get_job(job_id))

    async def list_jobs(self, limit: int = 20) -> list[ImportJobResponse]:
        stmt = select(ImportJob).where(ImportJob.organization_id == self.organization_id)
        if self.role not in (MembershipRole.OWNER.value, MembershipRole.ADMIN.value):
            stmt = stmt.where(ImportJob.created_by == self.user_id)
        res = await self.session.execute(stmt.order_by(ImportJob.created_at.desc()).limit(limit))
        return [await self.job_response(j) for j in res.scalars().all()]

    @staticmethod
    def item_response(item: ImportItem) -> ImportItemResponse:
        prov = {k: FieldProvenance.model_validate(v) for k, v in (item.provenance_json or {}).items()}
        data_raw = item.data_json or {}
        try:
            data = ImportItemData.model_validate(data_raw)
        except Exception:  # purged rows keep only the title
            data = ImportItemData(title=data_raw.get("title"))
        return ImportItemResponse(
            id=item.id,
            position=item.position,
            selected=item.selected,
            data=data,
            provenance=prov,
            mentions=ImportMentions.model_validate(item.mentions_json or {}),
            warnings=[ImportWarning.model_validate(w) for w in (item.warnings_json or [])],
            duplicates=[DuplicateCandidate.model_validate(d) for d in (item.duplicates_json or [])],
            duplicate_decision=DuplicateDecision(item.duplicate_decision) if item.duplicate_decision else None,
            source_ref=item.source_ref,
            raw_excerpt=item.raw_excerpt,
            result_status=ImportItemResult(item.result_status),
            created_task_id=item.created_task_id,
            result_error=item.result_error,
        )

    @staticmethod
    def summarize(job: ImportJob, items: list[ImportItem]) -> ImportSummary:
        selected = [i for i in items if i.selected]
        with_errors = [i for i in selected if has_blocking(i.warnings_json or [])]
        with_warnings = [
            i for i in items
            if not has_blocking(i.warnings_json or []) and any(w.get("severity") == "warning" for w in (i.warnings_json or []))
        ]
        complete = [i for i in items if not any(w.get("severity") in ("error", "warning") for w in (i.warnings_json or []))]
        return ImportSummary(
            total=len(items),
            selected=len(selected),
            complete=len(complete),
            with_warnings=len(with_warnings),
            with_errors=len(with_errors),
            can_confirm=job.status in EDITABLE and bool(selected) and not with_errors,
        )

    async def list_items(self, job_id: UUID) -> ImportItemsResponse:
        job = await self._get_job(job_id)
        items = await self._items(job)
        return ImportItemsResponse(
            items=[self.item_response(i) for i in items], summary=self.summarize(job, items)
        )

    # ------------------------------------------------------------------ analysis

    async def analyze(self, job_id: UUID, req: ImportAnalyzeRequest) -> ImportJobResponse:
        job = await self._get_job(job_id, for_update=True)
        if job.status in (ImportStatus.PROCESSING.value, ImportStatus.UPLOADED.value):
            raise ConflictError(code="IMPORT_ALREADY_PROCESSING", message="Esta importação já está sendo processada.")
        allowed = (
            ImportStatus.CONFIGURATION_REQUIRED.value,
            ImportStatus.REVIEW_REQUIRED.value,
            ImportStatus.READY_TO_IMPORT.value,
            ImportStatus.FAILED.value,
        )
        if job.status not in allowed:
            raise ConflictError(code="IMPORT_NOT_EDITABLE", message="Esta importação não pode mais ser reanalisada.")
        if job.source_type in (ImportSourceType.XLSX.value, ImportSourceType.CSV.value):
            if not job.storage_key:
                raise ImportError_("FILE_EXPIRED", "O arquivo original expirou. Envie-o novamente.")
            sheets = {s["name"]: s for s in (job.extraction_meta_json or {}).get("sheets", [])}
            sheet_name = req.sheet_name if job.source_type == ImportSourceType.XLSX.value else None
            if job.source_type == ImportSourceType.XLSX.value:
                if not sheet_name or sheet_name not in sheets:
                    raise ImportError_("SHEET_NOT_FOUND", "Selecione uma aba válida.")
            invalid = [v for v in req.column_mapping.values() if v is not None and v not in PULSE_FIELDS]
            if invalid:
                raise ImportError_("MAPPING_INVALID", "Mapeamento contém campos desconhecidos.")
            targets = [v for v in req.column_mapping.values() if v]
            if len(targets) != len(set(targets)):
                raise ImportError_("MAPPING_DUPLICATED", "Cada campo do PULSE só pode receber uma coluna.")
            if "title" not in targets:
                raise ImportError_("MAPPING_TITLE_REQUIRED", "Selecione a coluna que contém o título das tarefas.")
        elif job.source_text is None and job.storage_key is None:
            raise ImportError_("FILE_EXPIRED", "O conteúdo original expirou. Inicie uma nova importação.")

        if req.clear_default_project:
            job.default_project_id = None
        elif req.default_project_id is not None:
            await self._validate_project(req.default_project_id)
            job.default_project_id = req.default_project_id
        if req.reference_date is not None:
            job.reference_date = req.reference_date

        job.options_json = {
            "sheet_name": req.sheet_name,
            "header_row": req.header_row,
            "column_mapping": req.column_mapping,
            "header_overrides": req.header_overrides,
            "delimiter": req.delimiter,
            "date_format": req.date_format,
        }
        job.status = ImportStatus.PROCESSING.value
        job.attempts = 0
        job.locked_at = None
        job.next_attempt_at = None
        job.error_code = None
        job.error_message = None
        job.result_json = None
        await self.session.flush()
        return await self.job_response(job)

    # ------------------------------------------------------------------ preview editing

    async def update_item(self, job_id: UUID, item_id: UUID, payload: ImportItemUpdate) -> ImportItemsResponse:
        job = await self._get_job(job_id, for_update=True)
        if job.status not in EDITABLE:
            raise ConflictError(code="IMPORT_NOT_EDITABLE", message="A prévia não pode mais ser editada.")
        items = await self._items(job)
        item = next((i for i in items if i.id == item_id), None)
        if item is None:
            raise NotFoundError(code="IMPORT_ITEM_NOT_FOUND", message="Item não encontrado.")

        recompute = False
        if payload.data is not None:
            old = ImportItemData.model_validate(item.data_json)
            new = payload.data
            prov = dict(item.provenance_json or {})
            for f in TRACKED_FIELDS:
                if getattr(old, f) != getattr(new, f):
                    entry = dict(prov.get(f) or {})
                    entry.update({"source": FieldSource.USER.value, "note": "Definido na revisão.", "alternatives": []})
                    prov[f] = entry
                    if f in ("title", "project_id", "due_date"):
                        recompute = True
            item.data_json = new.model_dump(mode="json")
            item.provenance_json = prov
        if payload.confirm_fields:
            prov = dict(item.provenance_json or {})
            for f in payload.confirm_fields:
                if f in TRACKED_FIELDS:
                    entry = dict(prov.get(f) or {})
                    entry.update({"source": FieldSource.USER.value, "note": "Confirmado na revisão.", "alternatives": []})
                    prov[f] = entry
            item.provenance_json = prov
        if payload.selected is not None:
            item.selected = payload.selected
            recompute = True
        if payload.clear_duplicate_decision:
            item.duplicate_decision = None
        elif payload.duplicate_decision is not None:
            item.duplicate_decision = payload.duplicate_decision.value
            if payload.duplicate_decision == DuplicateDecision.DISCARD:
                item.selected = False

        ctx = await load_org_context(self.session, self.organization_id, job.timezone)
        revalidate_items(job, items, ctx, recompute_duplicates=recompute)
        refresh_job_status(job, items)
        await self.session.flush()
        return ImportItemsResponse(items=[self.item_response(i) for i in items], summary=self.summarize(job, items))

    async def bulk_update(self, job_id: UUID, payload: ImportBulkUpdate) -> ImportItemsResponse:
        job = await self._get_job(job_id, for_update=True)
        if job.status not in EDITABLE:
            raise ConflictError(code="IMPORT_NOT_EDITABLE", message="A prévia não pode mais ser editada.")
        items = await self._items(job)
        if payload.action == "set_project":
            await self._validate_project(payload.project_id)

        for item in items:
            data = ImportItemData.model_validate(item.data_json)
            mentions = ImportMentions.model_validate(item.mentions_json or {})
            prov = dict(item.provenance_json or {})
            if payload.action == "select_all":
                item.selected = item.duplicate_decision != DuplicateDecision.DISCARD.value
            elif payload.action == "deselect_all":
                item.selected = False
            elif payload.action == "select_valid":
                item.selected = not has_blocking(item.warnings_json or [])
            elif payload.action == "confirm_exact_assignees" and data.assignee_id is None:
                exact = [c for c in mentions.assignee_candidates if c.match == "EXACT"]
                if len(exact) == 1:
                    data.assignee_id = exact[0].user_id
                    prov["assignee_id"] = {"source": FieldSource.USER.value, "evidence": mentions.assignee_mention, "note": "Confirmado em lote (correspondência exata).", "alternatives": []}
            elif payload.action == "confirm_exact_projects" and data.project_id is None:
                exact = [c for c in mentions.project_candidates if c.match == "EXACT"]
                if len(exact) == 1:
                    data.project_id = exact[0].id
                    prov["project_id"] = {"source": FieldSource.USER.value, "evidence": mentions.project_mention, "note": "Confirmado em lote (correspondência exata).", "alternatives": []}
            elif payload.action == "set_project":
                data.project_id = payload.project_id
                prov["project_id"] = {"source": FieldSource.USER.value, "evidence": None, "note": "Definido em lote.", "alternatives": []}
            item.data_json = data.model_dump(mode="json")
            item.provenance_json = prov

        ctx = await load_org_context(self.session, self.organization_id, job.timezone)
        revalidate_items(job, items, ctx, recompute_duplicates=payload.action in ("set_project", "select_all", "select_valid"))
        refresh_job_status(job, items)
        await self.session.flush()
        return ImportItemsResponse(items=[self.item_response(i) for i in items], summary=self.summarize(job, items))

    # ------------------------------------------------------------------ cancel

    async def cancel(self, job_id: UUID) -> ImportJobResponse:
        job = await self._get_job(job_id, for_update=True)
        if job.status in (ImportStatus.IMPORTING.value, ImportStatus.COMPLETED.value, ImportStatus.COMPLETED_WITH_ERRORS.value):
            raise ConflictError(code="IMPORT_NOT_CANCELLABLE", message="Esta importação já foi confirmada e não pode ser cancelada.")
        if job.status != ImportStatus.CANCELLED.value:
            job.status = ImportStatus.CANCELLED.value
            job.cancelled_at = _now()
            job.locked_at = None
            await delete_original(job, self.storage)
            await self.audit.record(
                actor_id=self.user_id, entity_type="IMPORT_JOB", entity_id=job.id, action="IMPORT_CANCELLED", metadata_json=None
            )
            await self.session.flush()
        return await self.job_response(job)

    # ------------------------------------------------------------------ confirmation

    def _replay(self, job: ImportJob, items: list[ImportItem]) -> ImportConfirmResponse:
        r = job.result_json or {}
        return ImportConfirmResponse(
            job_id=job.id,
            status=ImportStatus(job.status),
            created=r.get("created", 0),
            skipped=r.get("skipped", 0),
            failed=r.get("failed", 0),
            dependencies_created=r.get("dependencies_created", 0),
            dependencies_failed=r.get("dependencies_failed", 0),
            items=[
                ImportConfirmItemResult(
                    item_id=i.id, position=i.position, title=(i.data_json or {}).get("title"),
                    result_status=ImportItemResult(i.result_status), created_task_id=i.created_task_id, error=i.result_error,
                )
                for i in items
            ],
            replayed=True,
        )

    async def confirm(self, job_id: UUID, idempotency_key: str) -> ImportConfirmResponse:
        job = await self._get_job(job_id, for_update=True)
        items = await self._items(job)
        done = (ImportStatus.COMPLETED.value, ImportStatus.COMPLETED_WITH_ERRORS.value)
        if job.confirm_idempotency_key == idempotency_key and job.status in done:
            return self._replay(job, items)
        if job.status == ImportStatus.IMPORTING.value:
            raise ConflictError(code="IMPORT_IN_PROGRESS", message="A importação já está sendo confirmada.")
        if job.status in done:
            raise ConflictError(code="IMPORT_ALREADY_COMPLETED", message="Esta importação já foi concluída.")
        if job.status not in EDITABLE:
            raise ConflictError(code="IMPORT_NOT_READY", message="A prévia ainda não está pronta para importação.")

        # Re-validate against the CURRENT organization state (members, projects, new tasks).
        ctx = await load_org_context(self.session, self.organization_id, job.timezone)
        revalidate_items(job, items, ctx, recompute_duplicates=True)
        refresh_job_status(job, items)
        selected = [i for i in items if i.selected]
        if not selected:
            await self.session.flush()
            raise ImportError_("IMPORT_NOTHING_SELECTED", "Selecione ao menos uma tarefa para importar.")
        if any(has_blocking(i.warnings_json or []) for i in selected):
            await self.session.flush()
            raise ImportError_(
                "IMPORT_HAS_BLOCKING_ERRORS",
                "Algumas tarefas selecionadas possuem pendências. Corrija-as ou remova-as da importação.",
            )

        # Atomic compare-and-set: only one confirmation can move the job to IMPORTING.
        res = await self.session.execute(
            update(ImportJob)
            .where(
                ImportJob.id == job.id,
                ImportJob.organization_id == self.organization_id,
                ImportJob.status.in_(EDITABLE),
            )
            .values(status=ImportStatus.IMPORTING.value, confirm_idempotency_key=idempotency_key)
            .execution_options(synchronize_session=False)
        )
        if (res.rowcount or 0) != 1:
            raise ConflictError(code="IMPORT_IN_PROGRESS", message="A importação já está sendo confirmada.")
        job.status = ImportStatus.IMPORTING.value
        job.confirm_idempotency_key = idempotency_key

        tasks = TaskService(self.session, self.organization_id, timezone_name=job.timezone)
        created_by_position: dict[int, UUID] = {}
        created = failed = 0

        for item in items:
            if not item.selected:
                if item.result_status == ImportItemResult.PENDING.value:
                    item.result_status = ImportItemResult.SKIPPED.value
                continue
            if item.created_task_id is not None:  # already created by an earlier attempt
                created_by_position[item.position] = item.created_task_id
                created += 1
                continue
            data = ImportItemData.model_validate(item.data_json)
            try:
                async with self.session.begin_nested():
                    task_id = await self._create_task(tasks, job, item, data)
                item.created_task_id = task_id
                item.result_status = ImportItemResult.CREATED.value
                item.result_error = None
                created_by_position[item.position] = task_id
                created += 1
            except PulseError as exc:
                item.result_status = ImportItemResult.FAILED.value
                item.result_error = exc.message[:500]
                failed += 1
            except Exception:  # noqa: BLE001
                logger.exception("Import item %s failed", item.id)
                item.result_status = ImportItemResult.FAILED.value
                item.result_error = "Erro inesperado ao criar esta tarefa."
                failed += 1

        dep_ok = dep_failed = 0
        for item in items:
            if item.result_status != ImportItemResult.CREATED.value:
                continue
            data = ImportItemData.model_validate(item.data_json)
            for dep_pos in data.depends_on:
                upstream = created_by_position.get(dep_pos)
                if upstream is None:
                    dep_failed += 1
                    continue
                try:
                    async with self.session.begin_nested():
                        await tasks.add_dependency(item.created_task_id, upstream, self.user_id)  # type: ignore[arg-type]
                    dep_ok += 1
                except PulseError:
                    dep_failed += 1

        skipped = sum(1 for i in items if i.result_status == ImportItemResult.SKIPPED.value)
        job.status = (ImportStatus.COMPLETED if failed == 0 else ImportStatus.COMPLETED_WITH_ERRORS).value
        job.completed_at = _now()
        job.result_json = {
            "created": created, "skipped": skipped, "failed": failed,
            "dependencies_created": dep_ok, "dependencies_failed": dep_failed,
        }
        await delete_original(job, self.storage)
        await self.audit.record(
            actor_id=self.user_id,
            entity_type="IMPORT_JOB",
            entity_id=job.id,
            action="IMPORT_CONFIRMED",
            metadata_json=job.result_json,
        )
        await self.session.flush()
        resp = self._replay(job, items)
        resp.replayed = False
        return resp

    async def _create_task(self, tasks: TaskService, job: ImportJob, item: ImportItem, data: ImportItemData) -> UUID:
        due_at = start_at = None
        due_has_time = True
        if data.due_date:
            due_at, due_has_time = TaskDeadlineService.to_storage_utc(data.due_date, data.due_time, job.timezone)
        if data.start_date:
            start_at, _ = TaskDeadlineService.to_storage_utc(data.start_date, data.start_time or time(0, 0), job.timezone)
        payload = TaskCreate(
            title=(data.title or "").strip(),
            description=data.description,
            project_id=data.project_id,
            status=data.status,
            priority=data.priority,
            start_at=start_at,
            due_at=due_at,
            due_has_time=due_has_time,
            assignee_id=data.assignee_id,
            label_ids=data.label_ids,
        )
        created = await tasks.create_task(payload=payload, actor_id=self.user_id)
        for entry in data.checklist:
            await tasks.add_checklist_item(created.id, ChecklistItemCreate(title=entry), self.user_id)
        await self.audit.record(
            actor_id=self.user_id,
            entity_type="TASK",
            entity_id=created.id,
            action="TASK_IMPORTED",
            metadata_json={"import_job_id": str(job.id), "source_type": job.source_type, "source_ref": item.source_ref},
        )
        return created.id
