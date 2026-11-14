from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Generic async repository for non-tenant entities."""

    def __init__(self, session: AsyncSession, model: type[ModelT]) -> None:
        self.session = session
        self.model = model

    async def get_by_id(self, entity_id: UUID) -> ModelT | None:
        result = await self.session.execute(
            select(self.model).where(self.model.id == entity_id)  # type: ignore[attr-defined]
        )
        return result.scalar_one_or_none()

    async def add(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        await self.session.flush()
        return entity


class TenantRepository(Generic[ModelT]):
    """
    Base repository for multi-tenant entities.

    Every query MUST include organization_id derived from the authenticated context.
    """

    def __init__(self, session: AsyncSession, model: type[ModelT], organization_id: UUID) -> None:
        self.session = session
        self.model = model
        self.organization_id = organization_id

    async def get_by_id(self, entity_id: UUID) -> ModelT | None:
        result = await self.session.execute(
            select(self.model).where(
                self.model.id == entity_id,  # type: ignore[attr-defined]
                self.model.organization_id == self.organization_id,  # type: ignore[attr-defined]
            )
        )
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 50, offset: int = 0) -> list[ModelT]:
        result = await self.session.execute(
            select(self.model)
            .where(self.model.organization_id == self.organization_id)  # type: ignore[attr-defined]
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

