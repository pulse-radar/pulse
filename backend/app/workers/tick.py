"""Single-process background processing for free-tier hosting.

When the platform offers no always-on background workers, the API process runs the
same idempotent batches the dedicated workers would run:

- `POST /internal/tick` (called every minute by a Cloudflare Workers Cron Trigger)
  processes due reminders, pending imports and the retention policy;
- after import writes, `kick_imports()` processes pending imports AFTER the HTTP
  response has been sent (FastAPI BackgroundTasks), so the user sees progress fast.

Safety does not depend on this module: jobs/reminders are claimed in PostgreSQL with
FOR UPDATE SKIP LOCKED, so ticks, kicks and dedicated workers can overlap safely.
"""

import asyncio
import logging
import time
from datetime import UTC, datetime

from app.workers import import_worker, reminder_worker

logger = logging.getLogger("pulse.worker.tick")

_imports_lock = asyncio.Lock()
_tick_lock = asyncio.Lock()
_last_purge: float = 0.0
PURGE_INTERVAL_SECONDS = 600


async def _drain_imports(deadline: float) -> dict[str, int]:
    totals = {"claimed": 0, "processed": 0, "failed": 0, "retry": 0}
    async with _imports_lock:
        while time.monotonic() < deadline:
            stats = await import_worker.run_once()
            for k in totals:
                totals[k] += stats.get(k, 0)
            if not stats.get("claimed"):
                break
    return totals


async def kick_imports(budget_seconds: float = 60.0) -> None:
    """Background task: process pending import jobs right after an import write."""
    if _imports_lock.locked():
        return  # a drain loop is already running in this process
    try:
        await _drain_imports(time.monotonic() + budget_seconds)
    except Exception:  # noqa: BLE001 — never crash the app from a background task
        logger.exception("Inline import processing failed")


async def _send_whatsapp() -> dict | None:
    from app.core.database import async_session_factory
    from app.integrations.whatsapp.registry import get_whatsapp_gateway
    from app.services.whatsapp import process_whatsapp_deliveries

    gateway = get_whatsapp_gateway()
    if gateway is None:
        return None
    from app.core.config import get_settings
    from app.services.whatsapp_groups import process_group_digests

    async with async_session_factory() as session:
        async with session.begin():
            individual = await process_whatsapp_deliveries(session, gateway)
    async with async_session_factory() as session:
        async with session.begin():
            groups = await process_group_digests(session, gateway, frontend_url=get_settings().frontend_url)
    return {"individual": individual, "groups": groups}


async def _send_weekly_reports() -> dict:
    from app.core.database import async_session_factory
    from app.integrations.email import get_email_sender
    from app.integrations.whatsapp.registry import get_whatsapp_gateway
    from app.services.weekly_report import process_weekly_reports

    async with async_session_factory() as session:
        async with session.begin():
            return await process_weekly_reports(
                session, email_sender=get_email_sender(), gateway=get_whatsapp_gateway()
            )


async def run_tick(budget_seconds: float = 25.0) -> dict:
    global _last_purge
    if _tick_lock.locked():
        return {"skipped": True}
    async with _tick_lock:
        deadline = time.monotonic() + budget_seconds
        result: dict = {"at": datetime.now(UTC).isoformat()}
        try:
            result["reminders"] = await reminder_worker.run_once()
        except Exception:  # noqa: BLE001
            logger.exception("Tick: reminder batch failed")
            result["reminders"] = "error"
        try:
            result["whatsapp"] = await _send_whatsapp()
        except Exception:  # noqa: BLE001
            logger.exception("Tick: WhatsApp batch failed")
            result["whatsapp"] = "error"
        try:
            from app.core.database import async_session_factory
            from app.services.push import process_push_deliveries

            async with async_session_factory() as session:
                async with session.begin():
                    result["push"] = await process_push_deliveries(session)
        except Exception:  # noqa: BLE001
            logger.exception("Tick: push batch failed")
            result["push"] = "error"
        try:
            result["weekly_report"] = await _send_weekly_reports()
        except Exception:  # noqa: BLE001
            logger.exception("Tick: weekly report failed")
            result["weekly_report"] = "error"
        try:
            from app.core.database import async_session_factory
            from app.services.capture.sync import run_capture_maintenance

            async with async_session_factory() as session:
                async with session.begin():
                    result["capture"] = await run_capture_maintenance(session)
        except Exception:  # noqa: BLE001
            logger.exception("Tick: capture maintenance failed")
            result["capture"] = "error"
        try:
            result["imports"] = await _drain_imports(deadline)
        except Exception:  # noqa: BLE001
            logger.exception("Tick: import batch failed")
            result["imports"] = "error"
        try:
            from app.services.deploy_watch import run_deploy_watch

            result["deploy_watch"] = await run_deploy_watch()
        except Exception:  # noqa: BLE001
            logger.exception("Tick: deploy watch failed")
            result["deploy_watch"] = "error"
        if time.monotonic() - _last_purge > PURGE_INTERVAL_SECONDS:
            try:
                result["retention"] = await import_worker.run_retention_once()
                _last_purge = time.monotonic()
            except Exception:  # noqa: BLE001
                logger.exception("Tick: retention failed")
                result["retention"] = "error"
        return result
