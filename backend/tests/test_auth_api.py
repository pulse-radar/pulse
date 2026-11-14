import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_me_and_refresh_flow(client: AsyncClient) -> None:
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

    access_token = reg_data["access_token"]
    refresh_token = reg_data["refresh_token"]

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "founder@pulse.dev"

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "founder@pulse.dev", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200

    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_res.status_code == 200
    assert "access_token" in refresh_res.json()


@pytest.mark.asyncio
async def test_unauthenticated_me_rejected(client: AsyncClient) -> None:
    res = await client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"

