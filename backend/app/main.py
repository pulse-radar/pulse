import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.internal import router as internal_router
from app.api.webhooks import router as webhooks_router
from app.api.v1.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.redis import redis_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    from app.integrations.whatsapp.registry import get_whatsapp_gateway

    gateway = get_whatsapp_gateway()
    start_task = asyncio.create_task(gateway.start()) if gateway is not None else None
    yield
    if gateway is not None:
        if start_task is not None and not start_task.done():
            start_task.cancel()
        await gateway.shutdown()
    await redis_manager.close()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="PULSE — Operational Radar for Tasks, Deadlines, Projects & Risk",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(internal_router)
    app.include_router(webhooks_router)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    return app


app = create_app()

