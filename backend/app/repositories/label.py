from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import TaskLabel, TaskLabelAssignment
from app.repositories.base import TenantRepository


class LabelRepository(TenantRepository[TaskLabel]):
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        super().__init__(session, TaskLabel, organization_id)

    async def get_by_name(self, name: str) -> TaskLabel | None:
        result = await self.session.execute(
            select(TaskLabel).where(
                TaskLabel.organization_id == self.organization_id,
                TaskLabel.name.ilike(name.strip()),
            )
        )
        return result.scalar_one_or_none()

    async def list_all_labels(self) -> list[TaskLabel]:
        result = await self.session.execute(
            select(TaskLabel)
            .where(TaskLabel.organization_id == self.organization_id)
            .order_by(TaskLabel.name.asc())
        )
        return list(result.scalars().all())

    async def create(self, label: TaskLabel) -> TaskLabel:
        self.session.add(label)
        await self.session.flush()
        return label

    async def delete_label(self, label: TaskLabel) -> None:
        await self.session.delete(label)
        await self.session.flush()

    async def assign_to_task(self, task_id: UUID, label_id: UUID) -> None:
        existing = await self.session.execute(
            select(TaskLabelAssignment).where(
                TaskLabelAssignment.organization_id == self.organization_id,
                TaskLabelAssignment.task_id == task_id,
                TaskLabelAssignment.label_id == label_id,
            )
        )
        if existing.scalar_one_or_none() is None:
            self.session.add(
                TaskLabelAssignment(
                    organization_id=self.organization_id,
                    task_id=task_id,
                    label_id=label_id,
                )
            )
            await self.session.flush()

    async def remove_from_task(self, task_id: UUID, label_id: UUID) -> None:
        await self.session.execute(
            delete(TaskLabelAssignment).where(
                TaskLabelAssignment.organization_id == self.organization_id,
                TaskLabelAssignment.task_id == task_id,
                TaskLabelAssignment.label_id == label_id,
            )
        )
        await self.session.flush()

