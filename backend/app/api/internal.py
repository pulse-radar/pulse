"""Internal endpoints for schedulers (not part of the public /api/v1 surface)."""

import secrets

from fastapi import APIRouter, Header

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, UnauthorizedError
from app.workers.tick import run_tick

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


@router.post("/tick")
async def tick(x_cron_secret: str | None = Header(default=None)) -> dict:
    settings = get_settings()
    if not settings.cron_secret:
        # Disabled unless explicitly configured: behaves as if the route does not exist.
        raise NotFoundError()
    if not x_cron_secret or not secrets.compare_digest(x_cron_secret, settings.cron_secret):
        raise UnauthorizedError(code="INVALID_CRON_SECRET", message="Invalid scheduler credentials.")
    return await run_tick()
