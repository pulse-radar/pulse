"""Error log: what broke for people using PULSE, grouped so repeats don't flood it."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from collections import defaultdict, deque
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.app_error import AppError

logger = logging.getLogger("pulse.errors")

# Noise from browser extensions / the network, not from PULSE itself.
IGNORED = re.compile(
    r"chrome-extension://|moz-extension://|runtime\.lastError|ResizeObserver loop|Failed to fetch|NetworkError|Load failed|"
    r"Loading chunk \d+ failed|Importing a module script failed|AbortError",
    re.I,
)
REPORTS_PER_MINUTE = 20
_recent: dict[str, deque[float]] = defaultdict(deque)


class ClientErrorReport(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    stack: str | None = Field(default=None, max_length=8000)
    url: str | None = Field(default=None, max_length=500)
    release: str | None = Field(default=None, max_length=40)


class AppErrorOut(BaseModel):
    id: UUID
    source: str
    message: str
    stack: str | None
    url: str | None
    user_agent: str | None
    release: str | None
    count: int
    created_at: datetime
    last_seen_at: datetime
    resolved_at: datetime | None
    organization_id: UUID | None


def allow_report(key: str, now: float | None = None) -> bool:
    """Simple per-client rate limit (in memory)."""
    now = now or time.monotonic()
    q = _recent[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= REPORTS_PER_MINUTE:
        return False
    q.append(now)
    return True


def fingerprint(source: str, message: str, stack: str | None) -> str:
    # Same message + same first frame = same problem (numbers/ids stripped so variants group together).
    first_frame = next((line.strip() for line in (stack or "").splitlines() if " at " in f" {line}" or "File " in line), "")
    norm = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|\d+", "#", f"{message}|{first_frame}")
    return hashlib.sha256(f"{source}|{norm}".encode()).hexdigest()


class AppErrorService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        *,
        source: str,
        message: str,
        stack: str | None = None,
        url: str | None = None,
        user_agent: str | None = None,
        release: str | None = None,
        organization_id: UUID | None = None,
        user_id: UUID | None = None,
    ) -> AppError | None:
        if IGNORED.search(f"{message}\n{stack or ''}"):
            return None
        fp = fingerprint(source, message, stack)
        now = datetime.now(UTC)
        stmt = select(AppError).where(AppError.fingerprint == fp)
        stmt = stmt.where(AppError.organization_id == organization_id if organization_id else AppError.organization_id.is_(None))
        existing = await self.session.scalar(stmt.limit(1))
        if existing is not None:
            existing.count += 1
            existing.last_seen_at = now
            existing.resolved_at = None  # it came back
            existing.url = (url or existing.url or "")[:500] or None
            existing.release = release or existing.release
            await self.session.flush()
            return existing
        row = AppError(
            organization_id=organization_id,
            user_id=user_id,
            source=source,
            fingerprint=fp,
            message=message[:2000],
            stack=(stack or "")[:8000] or None,
            url=(url or "")[:500] or None,
            user_agent=(user_agent or "")[:300] or None,
            release=(release or "")[:40] or None,
            last_seen_at=now,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    def _scope(self, stmt, organization_id: UUID, platform_admin: bool):
        if platform_admin:  # also sees errors that happened before login (no workspace)
            return stmt.where(or_(AppError.organization_id == organization_id, AppError.organization_id.is_(None)))
        return stmt.where(AppError.organization_id == organization_id)

    async def list(
        self, organization_id: UUID, *, platform_admin: bool, include_resolved: bool = False, limit: int = 50
    ) -> list[AppErrorOut]:
        stmt = self._scope(select(AppError), organization_id, platform_admin)
        if not include_resolved:
            stmt = stmt.where(AppError.resolved_at.is_(None))
        rows = (await self.session.scalars(stmt.order_by(AppError.last_seen_at.desc()).limit(limit))).all()
        return [AppErrorOut.model_validate(r, from_attributes=True) for r in rows]

    async def resolve(self, error_id: UUID, organization_id: UUID, *, platform_admin: bool, resolved: bool = True) -> AppErrorOut:
        row = await self.session.scalar(self._scope(select(AppError).where(AppError.id == error_id), organization_id, platform_admin))
        if row is None:
            raise NotFoundError(code="ERROR_NOT_FOUND", message="Erro não encontrado.")
        row.resolved_at = datetime.now(UTC) if resolved else None
        await self.session.flush()
        return AppErrorOut.model_validate(row, from_attributes=True)


async def record_backend_exception(request, exc: BaseException) -> None:
    """Called by the 500 handler: stores the failure in its own transaction (never raises)."""
    import traceback

    from app.core.database import async_session_factory

    try:
        async with async_session_factory() as session:
            async with session.begin():
                await AppErrorService(session).record(
                    source="backend",
                    message=f"{type(exc).__name__}: {exc}"[:2000] or type(exc).__name__,
                    stack="".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-8000:],
                    url=f"{request.method} {request.url.path}"[:500],
                    user_agent=request.headers.get("user-agent"),
                    release=os.environ.get("RENDER_GIT_COMMIT", "local")[:7],
                    organization_id=getattr(request.state, "organization_id", None),
                    user_id=getattr(request.state, "user_id", None),
                )
    except Exception:  # noqa: BLE001 — logging the error must never cause another one
        logger.warning("Could not store backend error")
