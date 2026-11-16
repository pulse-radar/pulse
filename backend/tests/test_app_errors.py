"""Error log: browser reports, API 500s, grouping, noise filter, admin view, isolation."""

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_auth
from app.core.database import get_db_session
from app.main import create_app
from app.models.app_error import AppError
from app.services import app_errors
from app.services.app_errors import fingerprint
from tests.test_whatsapp import _h, _register


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    app_errors._recent.clear()
    yield
    app_errors._recent.clear()


def test_fingerprint_groups_variants() -> None:
    a = fingerprint("frontend", "Cannot read properties of undefined (reading 'title') on task 12", "at TaskCard (TaskCard.tsx:10:5)")
    b = fingerprint("frontend", "Cannot read properties of undefined (reading 'title') on task 99", "at TaskCard (TaskCard.tsx:10:5)")
    c = fingerprint("frontend", "Another error", "at TaskCard (TaskCard.tsx:10:5)")
    assert a == b != c


@pytest.mark.asyncio
async def test_browser_errors_are_grouped_and_shown_to_admins(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await _register(client, "erros@pulse.dev", "Org Erros")
    h = _h(tokens)
    report = {"message": "TypeError: x is undefined", "stack": "at Kanban (Kanban.tsx:20:3)", "url": "/tasks", "release": "abc1234"}
    for _ in range(3):
        assert (await client.post("/api/v1/errors", json=report, headers=h)).status_code == 204
    # Extension noise is ignored; anonymous reports (login page) are accepted
    await client.post("/api/v1/errors", json={"message": "Unchecked runtime.lastError: Could not establish connection"}, headers=h)
    await client.post("/api/v1/errors", json={"message": "Erro na tela de login"})
    assert await db_session.scalar(select(func.count(AppError.id))) == 2

    listed = (await client.get("/api/v1/errors", headers=h)).json()
    assert len(listed) == 1  # the anonymous one belongs to no workspace
    err = listed[0]
    assert err["count"] == 3 and err["source"] == "frontend" and err["url"] == "/tasks" and err["release"] == "abc1234"

    resolved = (await client.post(f"/api/v1/errors/{err['id']}/resolve", headers=h)).json()
    assert resolved["resolved_at"] is not None
    assert (await client.get("/api/v1/errors", headers=h)).json() == []
    assert len((await client.get("/api/v1/errors?include_resolved=true", headers=h)).json()) == 1
    # It happens again -> reopened
    await client.post("/api/v1/errors", json=report, headers=h)
    again = (await client.get("/api/v1/errors", headers=h)).json()
    assert again[0]["count"] == 4 and again[0]["resolved_at"] is None

    other = await _register(client, "outra.erros@pulse.dev", "Outra Erros")
    assert (await client.get("/api/v1/errors", headers=_h(other))).json() == []
    assert (await client.post(f"/api/v1/errors/{err['id']}/resolve", headers=_h(other))).status_code == 404


@pytest.mark.asyncio
async def test_rate_limit_per_client(client: AsyncClient, db_session: AsyncSession) -> None:
    for i in range(30):
        await client.post("/api/v1/errors", json={"message": f"Erro diferente {chr(65 + i % 26)}{i}", "stack": f"at F{chr(65 + i)} (x.js)"})
    assert await db_session.scalar(select(func.count(AppError.id))) == app_errors.REPORTS_PER_MINUTE


@pytest.mark.asyncio
async def test_api_500_is_recorded_for_the_workspace(client: AsyncClient, db_session: AsyncSession, monkeypatch) -> None:
    import app.core.database as database

    tokens = await _register(client, "quebra@pulse.dev", "Org Quebra")
    monkeypatch.setattr(database, "async_session_factory", async_sessionmaker(bind=db_session.bind, expire_on_commit=False))

    app = create_app()

    async def _override_db():
        yield db_session

    app.dependency_overrides[get_db_session] = _override_db

    @app.get("/api/v1/_boom")
    async def boom(_auth=Depends(get_current_auth)):
        raise RuntimeError("banco caiu no meio")

    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        r = await c.get("/api/v1/_boom", headers=_h(tokens))
    assert r.status_code == 500 and "banco" not in r.text  # no internals leak to the user

    listed = (await client.get("/api/v1/errors", headers=_h(tokens))).json()
    assert listed[0]["source"] == "backend" and "RuntimeError: banco caiu no meio" in listed[0]["message"]
    assert listed[0]["url"] == "GET /api/v1/_boom" and "Traceback" in listed[0]["stack"]
