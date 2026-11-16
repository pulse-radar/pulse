"""Warns the platform admins when the site and the API are on different versions.

The frontend (Cloudflare) and the API (Render) are published separately. When one of them
does not update (e.g. Render waiting for a manual deploy), the site calls routes the API
does not have yet. Every few minutes the tick compares both versions; if they stay
different for MISMATCH_GRACE, the platform admins get one WhatsApp + e-mail (and another
one when it is back to normal).
"""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass

import httpx

logger = logging.getLogger("pulse.deploy_watch")

CHECK_INTERVAL_SECONDS = 600
MISMATCH_GRACE_SECONDS = 30 * 60
BUILD_META = re.compile(r'<meta\s+name="pulse-build"\s+content="([0-9a-f]{7,40})"', re.I)


@dataclass
class WatchState:
    last_check: float = 0.0
    mismatch_since: float | None = None
    alerted: tuple[str, str] | None = None


STATE = WatchState()


def api_version() -> str:
    return (os.environ.get("RENDER_GIT_COMMIT") or "local")[:7]


def evaluate(state: WatchState, api: str, site: str | None, now: float) -> str | None:
    """Returns the message to send now (or None). Mutates `state`."""
    if site is None or api == "local":
        return None  # site unreachable / local dev: nothing to compare
    site = site[:7]
    if site == api:
        state.mismatch_since = None
        if state.alerted is not None:
            state.alerted = None
            return f"✅ PULSE: site e API voltaram para a mesma versão ({api}). Tudo certo."
        return None
    if state.mismatch_since is None:
        state.mismatch_since = now
    if now - state.mismatch_since < MISMATCH_GRACE_SECONDS or state.alerted == (site, api):
        return None
    state.alerted = (site, api)
    minutes = int((now - state.mismatch_since) // 60)
    return (
        f"⚠️ PULSE: o site está na versão {site} e a API na {api} há {minutes} min.\n"
        "Normalmente é o Render que não publicou: entre em dashboard.render.com → pulse-api → "
        "Manual Deploy → Deploy latest commit.\n"
        "Se o Render já estiver na versão nova, confira o build do site no Cloudflare (Workers → pulse)."
    )


async def fetch_site_build(frontend_url: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            r = await client.get(frontend_url.rstrip("/") + "/", headers={"Cache-Control": "no-cache"})
        m = BUILD_META.search(r.text) if r.status_code == 200 else None
        return m.group(1) if m else None
    except httpx.HTTPError:
        return None


async def notify_platform_admins(text: str) -> int:
    """WhatsApp (confirmed numbers) + e-mail to PLATFORM_ADMIN_EMAILS. Returns how many were sent."""
    from sqlalchemy import func, select

    from app.core.config import get_settings
    from app.core.database import async_session_factory
    from app.integrations.email import OutgoingEmail, get_email_sender
    from app.integrations.whatsapp.registry import get_whatsapp_gateway
    from app.models.user import User

    settings = get_settings()
    emails = [e.strip().lower() for e in settings.platform_admin_emails.split(",") if e.strip()]
    if not emails:
        return 0
    async with async_session_factory() as session:
        users = (await session.scalars(select(User).where(func.lower(User.email).in_(emails)))).all()
    sent = 0
    gateway = get_whatsapp_gateway()
    sender = get_email_sender()
    for user in users:
        if gateway is not None and user.whatsapp_phone and user.whatsapp_verified_at:
            try:
                if (await gateway.send_text(user.whatsapp_phone, text)).success:
                    sent += 1
            except Exception:  # noqa: BLE001
                logger.warning("Deploy alert via WhatsApp failed")
        if sender is not None:
            try:
                await sender.send(
                    OutgoingEmail(
                        to=user.email,
                        subject="PULSE: " + text.splitlines()[0].lstrip("⚠️✅ ").removeprefix("PULSE: ")[:120],
                        html="<p>" + "<br>".join(text.splitlines()) + "</p>",
                        text=text,
                    )
                )
                sent += 1
            except Exception:  # noqa: BLE001
                logger.warning("Deploy alert via e-mail failed")
    return sent


async def run_deploy_watch(now: float | None = None) -> str:
    """Called by the tick; cheap (one HTTP GET every 10 min)."""
    from app.core.config import get_settings

    now = now or time.monotonic()
    if now - STATE.last_check < CHECK_INTERVAL_SECONDS:
        return "skip"
    STATE.last_check = now
    site = await fetch_site_build(get_settings().frontend_url)
    message = evaluate(STATE, api_version(), site, now)
    if message:
        await notify_platform_admins(message)
        return "alerted"
    return "ok" if site and site[:7] == api_version() else "mismatch" if site else "unknown"
