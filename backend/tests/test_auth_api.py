from datetime import timedelta

import pytest
from httpx import AsyncClient

from app.core.security import create_access_token


@pytest.mark.asyncio
async def test_register_login_me_refresh_and_logout_flow(client: AsyncClient) -> None:
    register_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "founder@pulse.dev",
            "full_name": "Victor Hugo",
            "password": "StrongPassword123!",
            "organization_name": "PULSE Core Team",
        },
    )
    assert register_res.status_code == 201
    reg_data = register_res.json()
    assert reg_data["token_type"] == "bearer"
    assert reg_data["user"]["email"] == "founder@pulse.dev"
    assert reg_data["organization"]["name"] == "PULSE Core Team"
    assert reg_data["organization"]["role"] == "OWNER"
    assert "pulse_access_token" in register_res.cookies
    assert "pulse_refresh_token" in register_res.cookies

    # Cookie-based /me works without explicit Authorization header
    me_cookie_res = await client.get("/api/v1/auth/me")
    assert me_cookie_res.status_code == 200
    assert me_cookie_res.json()["user"]["email"] == "founder@pulse.dev"

    # Bearer-based /me also works
    access_token = reg_data["access_token"]
    me_bearer_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_bearer_res.status_code == 200

    # Login with remember_me=False
    login_res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "founder@pulse.dev",
            "password": "StrongPassword123!",
            "remember_me": False,
        },
    )
    assert login_res.status_code == 200

    # Refresh via cookie or payload
    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": reg_data["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    assert "access_token" in refresh_res.json()

    # Logout clears cookies
    logout_res = await client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    assert logout_res.json()["status"] == "logged_out"


@pytest.mark.asyncio
async def test_unauthenticated_and_invalid_tokens_rejected(client: AsyncClient) -> None:
    res = await client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"

    invalid_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert invalid_res.status_code == 401
    assert invalid_res.json()["code"] == "INVALID_TOKEN"

    expired = create_access_token(
        subject="00000000-0000-0000-0000-000000000001",
        organization_id="00000000-0000-0000-0000-000000000002",
        role="OWNER",
        expires_delta=timedelta(minutes=-5),
    )
    expired_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert expired_res.status_code == 401
    assert expired_res.json()["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_public_signup_can_be_closed(client: AsyncClient, monkeypatch) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    assert (await client.get("/api/v1/auth/signup")).json() == {"open": True}  # dev/test default
    monkeypatch.setattr(settings, "public_signup", False)
    assert (await client.get("/api/v1/auth/signup")).json() == {"open": False}
    r = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Intruso", "email": "intruso@pulse.dev", "password": "StrongPassword123!", "organization_name": "Lotar"},
    )
    assert r.status_code == 403 and r.json()["code"] == "SIGNUP_CLOSED"
    monkeypatch.setattr(settings, "public_signup", None)
    monkeypatch.setattr(settings, "app_env", "production")
    assert settings.signup_open() is False  # production default: closed
