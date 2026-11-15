"""Pluggable Notification Provider abstractions for PULSE."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import NotificationChannel, NotificationStatus
from app.models.notification import Notification


@dataclass(frozen=True)
class DeliveryResult:
    status: NotificationStatus
    external_id: str | None = None
    error: str | None = None


class NotificationProvider(ABC):
    channel: NotificationChannel
    provider_name: str

    @abstractmethod
    async def send(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        recipient: str,
        notification_type: str,
        title: str,
        message: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        idempotency_key: str,
        metadata_json: dict | None = None,
    ) -> DeliveryResult:
        raise NotImplementedError


class InAppNotificationProvider(NotificationProvider):
    channel = NotificationChannel.IN_APP
    provider_name = "internal_in_app"

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def send(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        recipient: str,
        notification_type: str,
        title: str,
        message: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        idempotency_key: str,
        metadata_json: dict | None = None,
    ) -> DeliveryResult:
        existing = await self.session.execute(
            select(Notification.id).where(Notification.idempotency_key == idempotency_key)
        )
        existing_id = existing.scalar_one_or_none()
        if existing_id is not None:
            return DeliveryResult(
                status=NotificationStatus.SENT,
                external_id=str(existing_id),
            )

        notif = Notification(
            organization_id=organization_id,
            user_id=user_id,
            type=notification_type,
            title=title,
            message=message,
            entity_type=entity_type,
            entity_id=entity_id,
            is_read=False,
            metadata_json=metadata_json,
            idempotency_key=idempotency_key,
        )
        self.session.add(notif)
        await self.session.flush()
        return DeliveryResult(
            status=NotificationStatus.SENT,
            external_id=str(notif.id),
        )


class WhatsAppProvider(NotificationProvider):
    """
    Evolution API adapter placeholder.
    Does not fabricate delivery when Evolution API credentials are absent.
    """

    channel = NotificationChannel.WHATSAPP
    provider_name = "evolution_api"

    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = base_url
        self.api_key = api_key

    async def send(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        recipient: str,
        notification_type: str,
        title: str,
        message: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        idempotency_key: str,
        metadata_json: dict | None = None,
    ) -> DeliveryResult:
        if not self.base_url or not self.api_key:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                error="Evolution API provider is not configured in this environment.",
            )
        return DeliveryResult(
            status=NotificationStatus.FAILED,
            error="Evolution API transport is scheduled for Phase 04+/05 activation.",
        )


class EmailProvider(NotificationProvider):
    channel = NotificationChannel.EMAIL
    provider_name = "smtp_future"

    async def send(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        recipient: str,
        notification_type: str,
        title: str,
        message: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        idempotency_key: str,
        metadata_json: dict | None = None,
    ) -> DeliveryResult:
        return DeliveryResult(
            status=NotificationStatus.FAILED,
            error="Email provider is not enabled yet.",
        )

