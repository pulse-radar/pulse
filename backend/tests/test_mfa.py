"""Two-step verification: setup confirmation, login code, attempts limit, fallback, disable."""

import re

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.integrations.email as email_mod
from app.integrations.whatsapp.base import WhatsAppDeliveryResult
from tests.test_whatsapp import PASSWORD, _h, _last_code, _register, gateway  # noqa: F401


class FakeEmail:
    def __init__(self) -> None:
        self.sent = []

    async def send(self, message) -> None:
        self.sent.append(message)


def _code(text: str) -> str:
    return re.search(r"\b(\d{6})\b", text).group(1)


async def _login(client: AsyncClient, email: str, password: str = PASSWORD):
    client.cookies.clear()
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


@pytest.mark.asyncio
async def test_two_step_by_whatsapp_with_email_fallback(client: AsyncClient, db_session: AsyncSession, gateway, monkeypatch) -> None:
    mail = FakeEmail()
    monkeypatch.setattr(email_mod, "get_email_sender", lambda settings=None: mail)
    me = await _register(client, "mfa@pulse.dev", "Org MFA")
    h = _h(me)
    await client.post("/api/v1/whatsapp/me/phone", json={"phone": "11987654321"}, headers=h)
    await client.post("/api/v1/whatsapp/me/verify", json={"code": _last_code(gateway)}, headers=h)

    status = (await client.get("/api/v1/auth/mfa", headers=h)).json()
    assert status == {"enabled": False, "channel": None, "whatsapp_available": True, "email_available": True}

    # Enabling needs the code that was just sent (wrong code does not enable)
    setup = (await client.post("/api/v1/auth/mfa/setup", json={"channel": "WHATSAPP"}, headers=h)).json()
    assert setup["channel"] == "WHATSAPP" and setup["destination"].endswith("4321")
    code = _code(gateway.sent[-1][1])
    bad = await client.post("/api/v1/auth/mfa/confirm", json={"challenge_id": setup["challenge_id"], "code": "000000" if code != "000000" else "111111"}, headers=h)
    assert bad.status_code == 401
    ok = (await client.post("/api/v1/auth/mfa/confirm", json={"challenge_id": setup["challenge_id"], "code": code}, headers=h)).json()
    assert ok["enabled"] is True and ok["channel"] == "WHATSAPP"

    # Login: password alone does not open a session
    r = await _login(client, "mfa@pulse.dev")
    assert r.status_code == 202 and r.json()["mfa_required"] is True and "access_token" not in r.json()
    assert "pulse_access_token" not in r.cookies and not any("access" in c for c in client.cookies)
    challenge = r.json()["challenge_id"]
    code = _code(gateway.sent[-1][1])
    done = await client.post("/api/v1/auth/login/verify", json={"challenge_id": challenge, "code": code})
    assert done.status_code == 200 and done.json()["user"]["email"] == "mfa@pulse.dev"
    # Single use
    assert (await client.post("/api/v1/auth/login/verify", json={"challenge_id": challenge, "code": code})).status_code == 401

    # 5 wrong attempts burn the code, even though each request fails
    r = await _login(client, "mfa@pulse.dev")
    challenge, code = r.json()["challenge_id"], _code(gateway.sent[-1][1])
    wrong = "123456" if code != "123456" else "654321"
    for i in range(5):
        res = await client.post("/api/v1/auth/login/verify", json={"challenge_id": challenge, "code": wrong})
        assert res.status_code == 401
    assert "Muitas tentativas" in res.json()["message"]
    assert (await client.post("/api/v1/auth/login/verify", json={"challenge_id": challenge, "code": code})).status_code == 401

    # WhatsApp failing -> the code goes by e-mail
    gateway.fail_with = WhatsAppDeliveryResult(False, "fake", error="desconectado")
    r = await _login(client, "mfa@pulse.dev")
    assert r.status_code == 202 and r.json()["channel"] == "EMAIL" and r.json()["destination"].startswith("mf")
    code = _code(mail.sent[-1].text)
    assert (await client.post("/api/v1/auth/login/verify", json={"challenge_id": r.json()["challenge_id"], "code": code})).status_code == 200
    gateway.fail_with = None

    # Disabling requires the password
    assert (await client.post("/api/v1/auth/mfa/disable", json={"password": "errada"}, headers=h)).status_code == 401
    off = (await client.post("/api/v1/auth/mfa/disable", json={"password": PASSWORD}, headers=h)).json()
    assert off["enabled"] is False
    assert (await _login(client, "mfa@pulse.dev")).status_code == 200

    audit = (await client.get("/api/v1/audit?category=security", headers=h)).json()["items"]
    assert {"MFA_ENABLED", "MFA_CHALLENGE_FAILED", "MFA_DISABLED"} <= {i["action"] for i in audit}


@pytest.mark.asyncio
async def test_wrong_password_never_sends_a_code(client: AsyncClient, db_session: AsyncSession, monkeypatch) -> None:
    mail = FakeEmail()
    monkeypatch.setattr(email_mod, "get_email_sender", lambda settings=None: mail)
    me = await _register(client, "mfa.email@pulse.dev", "Org MFA Email")
    h = _h(me)
    setup = (await client.post("/api/v1/auth/mfa/setup", json={"channel": "EMAIL"}, headers=h)).json()
    await client.post("/api/v1/auth/mfa/confirm", json={"challenge_id": setup["challenge_id"], "code": _code(mail.sent[-1].text)}, headers=h)
    before = len(mail.sent)
    assert (await _login(client, "mfa.email@pulse.dev", "SenhaErrada123!")).status_code == 401
    assert len(mail.sent) == before
    assert (await client.post("/api/v1/auth/mfa/setup", json={"channel": "WHATSAPP"}, headers=h)).status_code == 422
