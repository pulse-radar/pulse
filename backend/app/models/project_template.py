from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDMixin


class ProjectTemplate(UUIDMixin, TenantMixin, TimestampMixin, Base):
    """A workspace's own template: a project (several tasks) or a single task."""

    __tablename__ = "project_templates"

    # PROJECT: several tasks (creates a project). TASK: a single reusable task.
    kind: Mapped[str] = mapped_column(String(16), default="PROJECT", nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str] = mapped_column(String(7), default="#6366F1", nullable=False)
    # [{"title", "description", "offset_days", "priority", "recurrence", "checklist",
    #   "required_checklist", "labels"}]
    items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    # Archived instead of deleted (keeps history; can be restored).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
