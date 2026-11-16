from datetime import date

from sqlalchemy import Boolean, Date, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDMixin


class WeeklyReportSettings(UUIDMixin, TenantMixin, TimestampMixin, Base):
    """Weekly management report of a workspace (defaults apply when there is no row)."""

    __tablename__ = "weekly_report_settings"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_weekly_report_org"),)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    weekday: Mapped[int] = mapped_column(Integer, default=4, nullable=False)  # 0=Mon ... 4=Fri
    hour: Mapped[int] = mapped_column(Integer, default=17, nullable=False)
    send_email: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    send_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_sent_on: Mapped[date | None] = mapped_column(Date, nullable=True)
