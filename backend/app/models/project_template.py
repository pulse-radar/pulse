from uuid import UUID

from sqlalchemy import JSON, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDMixin


class ProjectTemplate(UUIDMixin, TenantMixin, TimestampMixin, Base):
    """A workspace's own project template (tasks with day offsets and checklists)."""

    __tablename__ = "project_templates"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str] = mapped_column(String(7), default="#6366F1", nullable=False)
    # [{"title", "description", "offset_days", "priority", "recurrence", "checklist": [str]}]
    items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
