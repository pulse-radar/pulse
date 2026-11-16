"""WhatsApp provider abstraction."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class InboundMedia:
    """A photo/document received on the PULSE number (content is None when it could not be downloaded)."""

    filename: str
    content: bytes | None
    too_large: bool = False


@dataclass(frozen=True)
class WhatsAppDeliveryResult:
    success: bool
    provider: str
    external_message_id: str | None = None
    error: str | None = None
    # False when retrying cannot help (e.g. the number is not on WhatsApp).
    retryable: bool = True


@dataclass
class WhatsAppGatewayStatus:
    provider: str
    # disabled | idle | connecting | pairing | connected | logged_out | error
    state: str
    qr: str | None = None
    qr_generated_at: datetime | None = None
    phone: str | None = None
    last_error: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def can_send(self) -> bool:
        return self.state == "connected"


class WhatsAppGroupError(Exception):
    """User-facing reason why a group could not be joined/used."""


@dataclass(frozen=True)
class WhatsAppGroup:
    jid: str  # e.g. "120363012345678901@g.us"
    name: str


def is_group_jid(recipient: str) -> bool:
    return recipient.endswith("@g.us")


class WhatsAppGateway(ABC):
    """Platform-wide WhatsApp sender (one paired number serves every organization)."""

    name: str = "whatsapp"

    @abstractmethod
    def status(self) -> WhatsAppGatewayStatus: ...

    @abstractmethod
    async def send_text(self, phone: str, text: str) -> WhatsAppDeliveryResult:
        """Send to a phone (digits, E.164 without +) or to a group JID ("...@g.us")."""

    async def join_group(self, invite: str) -> WhatsAppGroup:  # pragma: no cover
        raise WhatsAppGroupError("Este provedor não suporta grupos.")

    async def leave_group(self, jid: str) -> None:  # pragma: no cover
        return None

    async def start(self) -> None:  # pragma: no cover - default no-op
        return None

    async def pair(self) -> None:  # pragma: no cover - default no-op
        return None

    async def logout(self) -> None:  # pragma: no cover - default no-op
        return None

    async def shutdown(self) -> None:  # pragma: no cover - default no-op
        return None


class WhatsAppProvider(ABC):
    """Domain-agnostic WhatsApp messaging interface."""

    @abstractmethod
    async def send_message(self, recipient: str, text: str) -> WhatsAppDeliveryResult: ...

    @abstractmethod
    async def send_to_contact(self, phone: str, text: str) -> WhatsAppDeliveryResult: ...

    @abstractmethod
    async def send_to_group(self, group_id: str, text: str) -> WhatsAppDeliveryResult: ...
