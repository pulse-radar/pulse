"""Asynchronous Smart Import worker.

PostgreSQL is the source of truth: jobs are claimed with FOR UPDATE SKIP LOCKED,
so several worker instances can run safely without Redis. The worker never
creates tasks — it only extracts and interprets content into preview items.
"""

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import async_session_factory
from app.integrations.ai import get_import_ai_provider
from app.integrations.ai.base import AIProvider
from app.integrations.storage.base import StorageProvider
from app.integrations.storage.local import get_storage_provider
from app.models.imports import ImportJob
from app.services.imports.processing import claim_jobs, process_job, purge_expired_imports

logger = logging.getLogger("pulse.worker.imports")

_UNSET = object()


async def _after_capture(session: AsyncSession, job: ImportJob, outcome: str) -> None:
    """Automatic capture jobs: confirm right away (mode AUTO) or ask for review (mode REVIEW)."""
    if outcome not in ("processed", "failed") or not (job.options_json or {}).get("capture"):
        return
    from app.services.capture.ingest import after_analysis

    try:
        async with session.begin_nested():
            await after_analysis(session, job)
    except Exception:  # noqa: BLE001 — the preview stays available in "Importar tarefas"
        logger.exception("Capture follow-up failed for import job %s", job.id)


async def process_pending_imports(
    session: AsyncSession,
    *,
    storage: StorageProvider | None = None,
    ai_provider: AIProvider | None | object = _UNSET,
    settings: Settings | None = None,
    now: datetime | None = None,
    limit: int = 5,
) -> dict[str, int]:
    """Claim and process due jobs within the given session (used by tests and run_once)."""
    settings = settings or get_settings()
    storage = storage or get_storage_provider()
    provider = get_import_ai_provider(settings) if ai_provider is _UNSET else ai_provider
    stats = {"claimed": 0, "processed": 0, "failed": 0, "retry": 0, "skipped": 0}
    jobs = await claim_jobs(session, settings, now=now, limit=limit)
    stats["claimed"] = len(jobs)
    for job in jobs:
        outcome = await process_job(session, job, storage, settings, provider, now=now)  # type: ignore[arg-type]
        stats[outcome] = stats.get(outcome, 0) + 1
        await _after_capture(session, job, outcome)
    await session.flush()
    return stats


async def run_once() -> dict[str, int]:
    settings = get_settings()
    storage = get_storage_provider()
    provider = get_import_ai_provider(settings)

    async with async_session_factory() as session:
        async with session.begin():
            jobs = await claim_jobs(session, settings)
            job_ids = [j.id for j in jobs]

    stats = {"claimed": len(job_ids), "processed": 0, "failed": 0, "retry": 0, "skipped": 0}
    for job_id in job_ids:
        async with async_session_factory() as session:
            async with session.begin():
                job = (
                    await session.execute(select(ImportJob).where(ImportJob.id == job_id))
                ).scalar_one_or_none()
                if job is None:
                    continue
                outcome = await process_job(session, job, storage, settings, provider)
                stats[outcome] = stats.get(outcome, 0) + 1
                await _after_capture(session, job, outcome)
    return stats


async def run_retention_once() -> dict[str, int]:
    settings = get_settings()
    async with async_session_factory() as session:
        async with session.begin():
            return await purge_expired_imports(session, get_storage_provider(), settings)


async def run_worker_loop() -> None:
    settings = get_settings()
    poll = settings.import_worker_poll_seconds
    logger.info(
        "PULSE import worker started (poll=%ss, external_ai=%s)",
        poll,
        settings.import_external_ai_active,
    )
    last_purge = datetime.min.replace(tzinfo=UTC)
    while True:
        try:
            stats = await run_once()
            if stats["claimed"]:
                logger.info("Import batch: %s", stats)
            if (datetime.now(UTC) - last_purge).total_seconds() > 600:
                purge = await run_retention_once()
                last_purge = datetime.now(UTC)
                if any(purge.values()):
                    logger.info("Import retention: %s", purge)
        except Exception:  # noqa: BLE001
            logger.exception("Import worker tick error")
        await asyncio.sleep(poll)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker_loop())
