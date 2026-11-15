"""Process-wide WhatsApp gateway (one paired number for the whole platform)."""

from app.core.config import Settings, get_settings
from app.integrations.whatsapp.base import WhatsAppGateway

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
