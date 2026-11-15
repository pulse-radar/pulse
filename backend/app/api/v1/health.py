import os

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.redis import redis_manager
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        version=(os.environ.get("RENDER_GIT_COMMIT") or "local")[:7],
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ReadinessResponse:
    db_up = False
    try:
        await session.execute(text("SELECT 1"))
        db_up = True
    except Exception:
        db_up = False

    redis_up = await redis_manager.ping()

    if not db_up:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if (db_up and redis_up) else "degraded",
        database="up" if db_up else "down",
        redis="up" if redis_up else "down",
    )

