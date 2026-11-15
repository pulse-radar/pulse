from datetime import date
from uuid import UUID

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDMixin


class WhatsAppGroupLink(UUIDMixin, TenantMixin, TimestampMixin, Base):
    """A WhatsApp group that receives the daily digest of a team or a project."""

    __tablename__ = "whatsapp_group_links"
    __table_args__ = (
        UniqueConstraint("organization_id", "target_type", "target_id", name="uq_whatsapp_group_target"),
    )

    target_type: Mapped[str] = mapped_column(String(16), nullable=False)  # TEAM | PROJECT
    target_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    group_jid: Mapped[str] = mapped_column(String(64), nullable=False)
    group_name: Mapped[str] = mapped_column(String(200), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    digest_hour: Mapped[int] = mapped_column(Integer, default=9, nullable=False)
    digest_minute: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weekdays_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo", nullable=False)
    last_digest_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class WhatsAppInboundMessage(UUIDMixin, TimestampMixin, Base):
    """Messages received by the PULSE number (dedupe, rate limit and "desfazer")."""

    __tablename__ = "whatsapp_inbound_messages"

    message_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    organization_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    task_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # TASK | HELP | UNDO | TODAY | IGNORED
