"""Password reset: no enumeration, single-use hashed tokens, expiry, rate limit, session kill."""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.integrations.email import ResendEmailSender, SmtpEmailSender, get_email_sender
from app.models.user import PasswordResetToken
from app.services import password_reset
from app.services.password_reset import PendingResetEmail, build_reset_email, hash_token

PASSWORD = "StrongPassword123!"
NEW_PASSWORD = "NovaSenhaSegura456!"


class _CaptureSender:
    name = "capture"

    def __init__(self) -> None:
        self.sent = []

    async def send(self, message) -> None:
        self.sent.append(message)


@pytest.fixture
def outbox(monkeypatch) -> _CaptureSender:
    sender = _CaptureSender()
    monkeypatch.setattr(password_reset, "get_email_sender", lambda settings=None: sender)
    return sender


async def _register(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ana Reset", "email": email, "password": PASSWORD, "organization_name": "Reset Org"},
    )
    assert res.status_code == 201, res.text
    client.cookies.clear()  # use explicit bearer tokens below
    return res.json()


def _token_from(outbox: _CaptureSender) -> str:
    link = outbox.sent[-1].text.split("acesse o link abaixo")[1].split("\n\n")[1].strip()
    return parse_qs(urlparse(link).query)["token"][0]


async def _token_count(session: AsyncSession) -> int:
    return (await session.execute(select(func.count(PasswordResetToken.id)))).scalar_one()


@pytest.mark.asyncio
async def test_forgot_does_not_reveal_whether_account_exists(client: AsyncClient, db_session, outbox) -> None:
    await _register(client, "existe@pulse.dev")
    known = await client.post("/api/v1/auth/password/forgot", json={"email": "existe@pulse.dev"})
    unknown = await client.post("/api/v1/auth/password/forgot", json={"email": "nao-existe@pulse.dev"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(outbox.sent) == 1 and outbox.sent[0].to == "existe@pulse.dev"
    assert await _token_count(db_session) == 1


@pytest.mark.asyncio
async def test_full_reset_flow_kills_old_sessions(client: AsyncClient, db_session, outbox) -> None:
    tokens = await _register(client, "fluxo@pulse.dev")
    old_access = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=old_access)).status_code == 200

    await client.post("/api/v1/auth/password/forgot", json={"email": "FLUXO@pulse.dev"})
    token = _token_from(outbox)
    # Only the hash is stored
    row = (await db_session.execute(select(PasswordResetToken))).scalar_one()
    assert row.token_hash == hash_token(token) and token not in row.token_hash

    assert (await client.get("/api/v1/auth/password/reset/validate", params={"token": token})).json() == {"valid": True}
    assert (await client.get("/api/v1/auth/password/reset/validate", params={"token": "x" * 40})).json() == {"valid": False}

    weak = await client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "123"})
    assert weak.status_code == 422

    res = await client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": NEW_PASSWORD})
    assert res.status_code == 200, res.text

    # Old access and refresh tokens are rejected immediately (no Redis needed)
    me = await client.get("/api/v1/auth/me", headers=old_access)
    assert me.status_code == 401 and me.json()["code"] == "SESSION_EXPIRED"
    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 401

    # Single use
    again = await client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "OutraSenha789!"})
    assert again.status_code == 400 and again.json()["code"] == "RESET_TOKEN_INVALID"

    old_login = await client.post("/api/v1/auth/login", json={"email": "fluxo@pulse.dev", "password": PASSWORD})
    assert old_login.status_code == 401
    new_login = await client.post("/api/v1/auth/login", json={"email": "fluxo@pulse.dev", "password": NEW_PASSWORD})
    assert new_login.status_code == 200
    # Sessions created after the change work, even within the same second
    fresh = {"Authorization": f"Bearer {new_login.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=fresh)).status_code == 200


@pytest.mark.asyncio
async def test_expired_and_superseded_tokens_are_rejected(client: AsyncClient, db_session, outbox) -> None:
    await _register(client, "expira@pulse.dev")
    await client.post("/api/v1/auth/password/forgot", json={"email": "expira@pulse.dev"})
    first = _token_from(outbox)
    await client.post("/api/v1/auth/password/forgot", json={"email": "expira@pulse.dev"})
    second = _token_from(outbox)
    # A new request invalidates the previous link
    assert (await client.get("/api/v1/auth/password/reset/validate", params={"token": first})).json()["valid"] is False

    row = (await db_session.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(second)))).scalar_one()
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.flush()
    res = await client.post("/api/v1/auth/password/reset", json={"token": second, "new_password": NEW_PASSWORD})
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_rate_limit_per_account(client: AsyncClient, db_session, outbox) -> None:
    await _register(client, "limite@pulse.dev")
    for _ in range(5):
        res = await client.post("/api/v1/auth/password/forgot", json={"email": "limite@pulse.dev"})
        assert res.status_code == 202  # always the same answer
    assert len(outbox.sent) == 3
    assert await _token_count(db_session) == 3


@pytest.mark.asyncio
async def test_login_rejects_unknown_email_like_wrong_password(client: AsyncClient) -> None:
    await _register(client, "timing@pulse.dev")
    wrong = await client.post("/api/v1/auth/login", json={"email": "timing@pulse.dev", "password": "errada123"})
    unknown = await client.post("/api/v1/auth/login", json={"email": "ninguem@pulse.dev", "password": "errada123"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_reset_email_escapes_user_content() -> None:
    msg = build_reset_email(
        PendingResetEmail(to="a@b.dev", name='<script>alert(1)</script> Silva', link="https://x.dev/reset-password?token=abc&x=\"1\"", minutes=30)
    )
    assert "<script>" not in msg.html and "&lt;script&gt;" in msg.html
    assert 'token=abc&amp;x=&quot;1&quot;' in msg.html
    assert "30 minutos" in msg.text


def test_email_sender_selection() -> None:
    assert get_email_sender(Settings(email_provider="none")) is None
    assert get_email_sender(Settings(email_provider="smtp", smtp_host="smtp.gmail.com")) is None  # incomplete
    smtp = get_email_sender(Settings(email_provider="smtp", smtp_host="smtp.gmail.com", smtp_username="u@gmail.com", smtp_password="app-pass"))
    assert isinstance(smtp, SmtpEmailSender)
    resend = get_email_sender(Settings(email_provider="resend", resend_api_key="re_x", email_from="PULSE <no-reply@x.dev>"))
    assert isinstance(resend, ResendEmailSender)
