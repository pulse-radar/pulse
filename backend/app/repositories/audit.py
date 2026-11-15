from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import ActivityLog
from app.models.user import User


class ActivityLogRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id

    async def record(
        self,
        *,
        actor_id: UUID | None,
        entity_type: str,
        entity_id: UUID,
        action: str,
        metadata_json: dict | None = None,
    ) -> ActivityLog:
        entry = ActivityLog(
            organization_id=self.organization_id,
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            metadata_json=metadata_json,
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_recent(self, limit: int = 10) -> list[tuple[ActivityLog, str | None]]:
        result = await self.session.execute(
            select(ActivityLog, User.full_name)
            .outerjoin(User, User.id == ActivityLog.actor_id)
            .where(ActivityLog.organization_id == self.organization_id)
            .order_by(ActivityLog.created_at.desc())
            .limit(limit)
        )
        return list(result.all())

