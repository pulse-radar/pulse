"""Process-wide WhatsApp gateway (one paired number for the whole platform)."""

from app.core.config import Settings, get_settings
from app.integrations.whatsapp.base import InboundMedia, WhatsAppGateway

_gateway: WhatsAppGateway | None = None
_initialized = False


def get_whatsapp_gateway(settings: Settings | None = None) -> WhatsAppGateway | None:
    """The configured gateway, or None when WhatsApp delivery is disabled."""
    global _gateway, _initialized
    if not _initialized:
        s = settings or get_settings()
        if s.whatsapp_provider == "embedded" and s.database_url.startswith("postgresql"):
            from app.integrations.whatsapp.embedded import EmbeddedWhatsAppGateway

            _gateway = EmbeddedWhatsAppGateway(s)
            _gateway.on_message = handle_inbound_message
        _initialized = True
    return _gateway


def set_whatsapp_gateway(gateway: WhatsAppGateway | None) -> None:
    """Override the gateway (tests)."""
    global _gateway, _initialized
    _gateway = gateway
    _initialized = True


def reset_whatsapp_gateway() -> None:
    global _gateway, _initialized
    _gateway = None
    _initialized = False


async def handle_inbound_message(
    phone: str, message_id: str, text: str, quoted_id: str | None = None, media: InboundMedia | None = None
) -> str | None:
    """Gateway callback: process one received message in its own DB transaction."""
    from sqlalchemy.exc import IntegrityError

    from app.core.database import async_session_factory
    from app.services.whatsapp_inbound.service import WhatsAppInboundService

    try:
        async with async_session_factory() as session:
            async with session.begin():
                result = await WhatsAppInboundService(session, get_settings().frontend_url).handle(
                    phone=phone, message_id=message_id, text=text, quoted_id=quoted_id, media=media
                )
    except IntegrityError:
        return None  # same message processed concurrently: everything was rolled back
    return result.reply
