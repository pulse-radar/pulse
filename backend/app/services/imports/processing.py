"""Background pipeline executed by the import worker (never inside an HTTP request).

UPLOADED   --inspect-->  CONFIGURATION_REQUIRED   (XLSX/CSV structure: sheets, headers, samples)
PROCESSING --analyze-->  REVIEW_REQUIRED | READY_TO_IMPORT   (preview items; NO tasks created)
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.enums import (
    ImportItemResult,
    ImportSourceType,
    ImportStatus,
    TERMINAL_IMPORT_STATUSES,
)
from app.integrations.ai.base import AIProvider, AIProviderError, AIProviderTransientError
from app.integrations.storage.base import StorageError, StorageProvider
from app.models.imports import ImportItem, ImportJob
from app.repositories.audit import ActivityLogRepository
from app.schemas.imports import ImportItemData, ImportMentions
from app.services.imports.errors import ImportError_
from app.services.imports.extractors import (
    CsvExtractor,
    PdfExtractor,
    TabularInspection,
    XlsxExtractor,
    serialize_text_document,
    stored_text_document,
)
from app.services.imports.interpretation import CandidateTask, HeuristicTextInterpreter, LLMTextInterpreter
from app.services.imports.mapping import rows_to_candidates, suggest_mapping
from app.services.imports.resolver import (
    OrgContext,
    batch_duplicates,
    build_item,
    find_duplicates,
    has_blocking,
    link_dependency_candidates,
    load_org_context,
    validate_item,
)

logger = logging.getLogger("pulse.imports.processing")


class TransientAnalysisError(Exception):
    """Retryable failure; the job is rescheduled without changing its state."""


def _now() -> datetime:
    return datetime.now(UTC)


async def _read_original(job: ImportJob, storage: StorageProvider) -> bytes:
    if not job.storage_key:
        raise ImportError_(
            "FILE_EXPIRED",
            "O arquivo original não está mais disponível (política de retenção). Envie o arquivo novamente.",
        )
    try:
        return await storage.get_object(job.storage_key)
    except StorageError as exc:
        raise ImportError_("FILE_EXPIRED", "O arquivo original não está mais disponível. Envie-o novamente.") from exc


async def delete_original(job: ImportJob, storage: StorageProvider) -> None:
    if job.storage_key:
        try:
            await storage.delete_object(job.storage_key)
        except StorageError:
            logger.warning("Could not delete stored import file for job %s", job.id)
        job.storage_key = None
        job.file_deleted_at = _now()


def _inspection_meta(insp: TabularInspection) -> dict[str, Any]:
    return {
        "sheets": [
            {
                "name": s.name,
                "row_count": s.row_count,
                "header_row": s.header_row,
                "headers": s.headers,
                "sample_rows": s.sample_rows,
                "top_rows": s.top_rows,
                "suggested_mapping": suggest_mapping(s.headers),
            }
            for s in insp.sheets
        ],
        "encoding": insp.encoding,
        "delimiter": insp.delimiter,
        "warnings": insp.warnings,
    }


async def inspect_job(job: ImportJob, storage: StorageProvider, settings: Settings) -> None:
    content = await _read_original(job, storage)
    if job.source_type == ImportSourceType.XLSX.value:
        insp = await asyncio.to_thread(XlsxExtractor(settings).inspect, content)
    else:
        delimiter = (job.options_json or {}).get("delimiter")
        insp = await asyncio.to_thread(CsvExtractor(settings).inspect, content, delimiter)
    job.extraction_meta_json = _inspection_meta(insp)
    job.warnings_json = list(insp.warnings)
    job.status = ImportStatus.CONFIGURATION_REQUIRED.value


async def _interpret_text(
    job: ImportJob,
    storage: StorageProvider,
    settings: Settings,
    ai_provider: AIProvider | None,
) -> tuple[list[CandidateTask], str, list[str]]:
    meta = dict(job.extraction_meta_json or {})
    if job.source_text is None:
        if job.source_type != ImportSourceType.PDF.value:
            raise ImportError_("CONTENT_EMPTY", "Não há texto para analisar.")
        content = await _read_original(job, storage)
        doc = await asyncio.to_thread(PdfExtractor(settings).extract, content)
        text, blocks = serialize_text_document(doc)
        job.source_text = text
        meta.update({"blocks": blocks, "page_count": doc.page_count, "warnings": doc.warnings})
        job.extraction_meta_json = meta
        # The extracted text is all we need from now on: drop the original PDF immediately.
        await delete_original(job, storage)
    doc = stored_text_document(job.source_text, meta)
    warnings = list(meta.get("warnings") or [])

    if ai_provider is not None:
        llm = LLMTextInterpreter(
            ai_provider, job.reference_date, job.timezone, settings.import_max_items, settings.import_ai_max_input_chars
        )
        try:
            candidates, guard_notes = await asyncio.wait_for(
                llm.interpret(doc), timeout=settings.import_ai_timeout_seconds
            )
            return candidates, llm.name, warnings + guard_notes
        except (AIProviderTransientError, asyncio.TimeoutError) as exc:
            if job.attempts < job.max_attempts:
                raise TransientAnalysisError(type(exc).__name__) from exc
            warnings.append("A IA externa ficou indisponível; a interpretação local do PULSE foi aplicada.")
        except AIProviderError as exc:
            logger.info("AI provider permanent failure for job %s: %s", job.id, exc.code)
            msg = {
                "AI_RESPONSE_INVALID": "A resposta da IA era inválida e foi descartada; a interpretação local do PULSE foi aplicada.",
                "AI_REFUSED": "A IA não processou este conteúdo; a interpretação local do PULSE foi aplicada.",
            }.get(exc.code, "A IA externa não pôde ser usada; a interpretação local do PULSE foi aplicada.")
            warnings.append(msg)
        except ValueError:
            warnings.append("Documento extenso demais para a IA externa; a interpretação local do PULSE foi aplicada.")

    heuristic = HeuristicTextInterpreter(job.reference_date, settings.import_max_items)
    return heuristic.interpret(doc), heuristic.name, warnings


async def _tabular_candidates(job: ImportJob, storage: StorageProvider, settings: Settings) -> tuple[list[CandidateTask], str, list[str]]:
    opts = job.options_json or {}
    mapping: dict[str, str | None] = opts.get("column_mapping") or {}
    if "title" not in mapping.values():
        raise ImportError_("MAPPING_TITLE_REQUIRED", "Selecione a coluna que contém o título das tarefas.")
    content = await _read_original(job, storage)
    if job.source_type == ImportSourceType.XLSX.value:
        table = await asyncio.to_thread(
            XlsxExtractor(settings).extract, content, opts.get("sheet_name"), opts.get("header_row")
        )
        label = opts.get("sheet_name")
    else:
        table = await asyncio.to_thread(
            CsvExtractor(settings).extract, content, opts.get("delimiter"), opts.get("header_row")
        )
        label = None
    if not table.rows:
        raise ImportError_("CONTENT_EMPTY", "A aba selecionada não possui linhas de dados.")
    if len(table.rows) > settings.import_max_items:
        raise ImportError_(
            "ITEM_LIMIT_EXCEEDED",
            f"A importação aceita até {settings.import_max_items} tarefas por vez; esta aba tem {len(table.rows)} linhas. Divida o arquivo.",
        )
    unknown = [h for h in mapping if h not in table.headers]
    if unknown:
        raise ImportError_("MAPPING_INVALID", "O mapeamento referencia colunas que não existem na aba selecionada.")
    cands = rows_to_candidates(
        table,
        mapping,
        reference=job.reference_date,
        date_format=opts.get("date_format", "DMY"),
        sheet_label=label,
        max_items=settings.import_max_items,
    )
    return cands, "column-mapping-v1", list((job.extraction_meta_json or {}).get("warnings") or [])


def refresh_job_status(job: ImportJob, items: list[ImportItem]) -> None:
    if job.status not in (ImportStatus.REVIEW_REQUIRED.value, ImportStatus.READY_TO_IMPORT.value, ImportStatus.PROCESSING.value):
        return
    selected = [i for i in items if i.selected]
    ok = bool(selected) and not any(has_blocking(i.warnings_json or []) for i in selected)
    job.status = (ImportStatus.READY_TO_IMPORT if ok else ImportStatus.REVIEW_REQUIRED).value


def revalidate_items(job: ImportJob, items: list[ImportItem], ctx: OrgContext, recompute_duplicates: bool) -> None:
    positions = {i.position for i in items}
    datas = {i.position: ImportItemData.model_validate(i.data_json) for i in items}
    in_batch = batch_duplicates([(p, d) for p, d in sorted(datas.items()) if any(i.position == p and i.selected for i in items)])
    for item in items:
        data = datas[item.position]
        mentions = ImportMentions.model_validate(item.mentions_json or {})
        if recompute_duplicates:
            dups = find_duplicates(data, ctx) + in_batch.get(item.position, [])
            new_dups = [d.model_dump(mode="json") for d in dups]
            # A previous explicit decision stays valid only for the same set of candidates.
            old_keys = {(d.get("task_id"), d.get("position")) for d in (item.duplicates_json or [])}
            new_keys = {(d.get("task_id"), d.get("position")) for d in new_dups}
            if not new_keys <= old_keys:
                if item.duplicate_decision == "IMPORT_ANYWAY":
                    item.duplicate_decision = None
            item.duplicates_json = new_dups
        from app.schemas.imports import DuplicateCandidate

        dups_models = [DuplicateCandidate.model_validate(d) for d in (item.duplicates_json or [])]
        warnings = validate_item(
            data, item.provenance_json or {}, mentions, dups_models, item.duplicate_decision,
            ctx, positions, item.position, job.reference_date,
        )
        item.warnings_json = [w.model_dump(mode="json") for w in warnings]


async def analyze_job(
    session: AsyncSession,
    job: ImportJob,
    storage: StorageProvider,
    settings: Settings,
    ai_provider: AIProvider | None,
) -> None:
    if job.source_type in (ImportSourceType.XLSX.value, ImportSourceType.CSV.value):
        candidates, interpreter, warnings = await _tabular_candidates(job, storage, settings)
    else:
        candidates, interpreter, warnings = await _interpret_text(job, storage, settings, ai_provider)

    candidates = [c for c in candidates if c.title or c.due.date or c.assignee_mention][: settings.import_max_items]
    if not candidates:
        raise ImportError_(
            "CONTENT_INSUFFICIENT",
            "Não identificamos tarefas neste conteúdo. Use frases com ações (ex.: \"Enviar relatório até 20/11\") ou uma lista.",
        )

    ctx = await load_org_context(session, job.organization_id, job.timezone)
    await session.execute(delete(ImportItem).where(ImportItem.job_id == job.id, ImportItem.organization_id == job.organization_id))

    built = []
    for pos, cand in enumerate(candidates):
        data, prov, mentions = build_item(cand, ctx, job.default_project_id)
        built.append((pos, data, prov, mentions, cand))
    link_dependency_candidates([(p, d, m) for p, d, _, m, _ in built])

    items: list[ImportItem] = []
    for pos, data, prov, mentions, cand in built:
        item = ImportItem(
            organization_id=job.organization_id,
            job_id=job.id,
            position=pos,
            selected=True,
            data_json=data.model_dump(mode="json"),
            provenance_json=prov,
            mentions_json=mentions.model_dump(mode="json"),
            duplicates_json=[],
            source_ref=(cand.source_ref or "")[:120] or None,
            raw_excerpt=cand.raw_excerpt,
            result_status=ImportItemResult.PENDING.value,
        )
        session.add(item)
        items.append(item)
    revalidate_items(job, items, ctx, recompute_duplicates=True)
    await session.flush()

    job.interpreter = interpreter
    job.warnings_json = warnings
    job.analyzed_at = _now()
    job.error_code = None
    job.error_message = None
    job.status = ImportStatus.PROCESSING.value
    refresh_job_status(job, items)
    await ActivityLogRepository(session, job.organization_id).record(
        actor_id=job.created_by,
        entity_type="IMPORT_JOB",
        entity_id=job.id,
        action="IMPORT_ANALYZED",
        metadata_json={"items": len(items), "interpreter": interpreter, "source_type": job.source_type},
    )


async def process_job(
    session: AsyncSession,
    job: ImportJob,
    storage: StorageProvider,
    settings: Settings,
    ai_provider: AIProvider | None,
    now: datetime | None = None,
) -> str:
    """Process one claimed job. Returns an outcome label for worker stats."""
    current = now or _now()
    try:
        async with session.begin_nested():
            if job.status == ImportStatus.UPLOADED.value:
                await inspect_job(job, storage, settings)
            elif job.status == ImportStatus.PROCESSING.value:
                await analyze_job(session, job, storage, settings, ai_provider)
            else:
                return "skipped"
        job.locked_at = None
        job.next_attempt_at = None
        return "processed"
    except ImportError_ as exc:
        job.status = ImportStatus.FAILED.value
        job.error_code = exc.code
        job.error_message = exc.message[:500]
        job.locked_at = None
        if exc.code in ("FILE_CORRUPTED", "FILE_HAS_MACROS", "PDF_ENCRYPTED"):
            await delete_original(job, storage)
        return "failed"
    except TransientAnalysisError:
        job.locked_at = None
        job.next_attempt_at = current + timedelta(seconds=min(600, 15 * (2 ** job.attempts)))
        return "retry"
    except Exception:  # noqa: BLE001 — never log document content, only the job id
        logger.exception("Unexpected failure processing import job %s", job.id)
        job.locked_at = None
        if job.attempts < job.max_attempts:
            job.next_attempt_at = current + timedelta(seconds=min(600, 15 * (2 ** job.attempts)))
            return "retry"
        job.status = ImportStatus.FAILED.value
        job.error_code = "PROCESSING_ERROR"
        job.error_message = "Não foi possível processar a importação. Tente novamente."
        return "failed"


async def claim_jobs(session: AsyncSession, settings: Settings, now: datetime | None = None, limit: int = 5) -> list[ImportJob]:
    current = now or _now()
    stale_before = current - timedelta(seconds=settings.import_ai_timeout_seconds * 3)
    stmt = (
        select(ImportJob)
        .where(
            ImportJob.status.in_([ImportStatus.UPLOADED.value, ImportStatus.PROCESSING.value]),
            (ImportJob.next_attempt_at.is_(None)) | (ImportJob.next_attempt_at <= current),
            (ImportJob.locked_at.is_(None)) | (ImportJob.locked_at < stale_before),
        )
        .order_by(ImportJob.created_at.asc())
        .limit(limit)
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    jobs = list((await session.execute(stmt)).scalars().all())
    for job in jobs:
        job.locked_at = current
        job.attempts += 1
    await session.flush()
    return jobs


async def purge_expired_imports(
    session: AsyncSession, storage: StorageProvider, settings: Settings, now: datetime | None = None
) -> dict[str, int]:
    """Apply docs/IMPORT-RETENTION.md. Idempotent."""
    current = now or _now()
    stats = {"files_deleted": 0, "jobs_expired": 0, "data_purged": 0, "jobs_deleted": 0}
    terminal = [s.value for s in TERMINAL_IMPORT_STATUSES]

    file_cutoff = current - timedelta(hours=settings.import_file_retention_hours)
    res = await session.execute(
        select(ImportJob).where(
            ImportJob.storage_key.is_not(None),
            (ImportJob.status.in_(terminal)) | (ImportJob.created_at < file_cutoff),
            ImportJob.status != ImportStatus.IMPORTING.value,
        )
    )
    for job in res.scalars().all():
        await delete_original(job, storage)
        stats["files_deleted"] += 1

    data_cutoff = current - timedelta(days=settings.import_data_retention_days)
    res = await session.execute(
        select(ImportJob).where(ImportJob.data_purged_at.is_(None), ImportJob.updated_at < data_cutoff)
    )
    for job in res.scalars().all():
        if job.status == ImportStatus.IMPORTING.value:
            continue
        if job.status not in terminal:
            job.status = ImportStatus.CANCELLED.value
            job.error_code = "EXPIRED"
            job.error_message = "A prévia expirou pela política de retenção e não foi importada."
            job.cancelled_at = current
            stats["jobs_expired"] += 1
        job.source_text = None
        job.extraction_meta_json = None
        job.data_purged_at = current
        items = (await session.execute(select(ImportItem).where(ImportItem.job_id == job.id))).scalars().all()
        for item in items:
            title = (item.data_json or {}).get("title")
            item.data_json = {"title": title}
            item.provenance_json = None
            item.mentions_json = None
            item.duplicates_json = None
            item.raw_excerpt = None
        stats["data_purged"] += 1

    history_cutoff = current - timedelta(days=settings.import_history_retention_days)
    res = await session.execute(
        delete(ImportJob).where(ImportJob.updated_at < history_cutoff, ImportJob.status.in_(terminal), ImportJob.storage_key.is_(None))
    )
    stats["jobs_deleted"] = res.rowcount or 0
    await session.flush()
    return stats
