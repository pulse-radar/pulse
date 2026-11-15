"""Transactional e-mail delivery (SMTP or Resend), isolated behind a small interface."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger("pulse.email")


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    html: str
    text: str


class EmailDeliveryError(Exception):
    """Raised when the provider could not accept the message."""


class EmailSender(ABC):
    name = "abstract"

    @abstractmethod
    async def send(self, message: OutgoingEmail) -> None: ...


class SmtpEmailSender(EmailSender):
    """Any SMTP server, e.g. Gmail with an app password (smtp.gmail.com:587, STARTTLS)."""

    name = "smtp"

    def __init__(self, settings: Settings) -> None:
        self.s = settings

    def _send_sync(self, message: OutgoingEmail) -> None:
        msg = EmailMessage()
        sender_name, sender_addr = parseaddr(self.s.email_from or self.s.smtp_username)
        msg["From"] = formataddr((sender_name or "PULSE", sender_addr))
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.text)
        msg.add_alternative(message.html, subtype="html")
        context = ssl.create_default_context()
        try:
            if self.s.smtp_use_ssl:
                with smtplib.SMTP_SSL(self.s.smtp_host, self.s.smtp_port, context=context, timeout=20) as smtp:
                    smtp.login(self.s.smtp_username, self.s.smtp_password)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=20) as smtp:
                    smtp.starttls(context=context)
                    smtp.login(self.s.smtp_username, self.s.smtp_password)
                    smtp.send_message(msg)
        except (smtplib.SMTPException, OSError) as exc:
            raise EmailDeliveryError(type(exc).__name__) from exc

    async def send(self, message: OutgoingEmail) -> None:
        await asyncio.to_thread(self._send_sync, message)


class ResendEmailSender(EmailSender):
    """Resend HTTP API (requires a verified sending domain for arbitrary recipients)."""

    name = "resend"

    def __init__(self, settings: Settings) -> None:
        self.s = settings

    async def send(self, message: OutgoingEmail) -> None:
        async with httpx.AsyncClient(timeout=20) as client:
            res = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {self.s.resend_api_key}"},
                json={
                    "from": self.s.email_from,
                    "to": [message.to],
                    "subject": message.subject,
                    "html": message.html,
                    "text": message.text,
                },
            )
        if res.status_code >= 300:
            raise EmailDeliveryError(f"resend status {res.status_code}")


def get_email_sender(settings: Settings | None = None) -> EmailSender | None:
    """Configured sender, or None when e-mail delivery is not configured."""
    s = settings or get_settings()
    if s.email_provider == "smtp" and s.smtp_host and s.smtp_username and s.smtp_password:
        return SmtpEmailSender(s)
    if s.email_provider == "resend" and s.resend_api_key and s.email_from:
        return ResendEmailSender(s)
    return None
