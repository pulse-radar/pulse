from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class WhatsAppDeliveryResult:
    success: bool
    provider: str
    external_message_id: str | None = None
    error: str | None = None


class WhatsAppProvider(ABC):
    """Domain-agnostic WhatsApp messaging interface."""

    @abstractmethod
    async def send_message(self, recipient: str, text: str) -> WhatsAppDeliveryResult: ...

    @abstractmethod
    async def send_to_contact(self, phone: str, text: str) -> WhatsAppDeliveryResult: ...

    @abstractmethod
    async def send_to_group(self, group_id: str, text: str) -> WhatsAppDeliveryResult: ...

