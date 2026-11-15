from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.task import TaskLabel
from app.repositories.audit import ActivityLogRepository
from app.repositories.label import LabelRepository
from app.repositories.task import TaskRepository
from app.schemas.label import LabelCreate, LabelResponse, LabelUpdate


class LabelService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id
        self.repo = LabelRepository(session, organization_id)
        self.tasks = TaskRepository(session, organization_id)
        self.audit = ActivityLogRepository(session, organization_id)

    async def list_labels(self) -> list[LabelResponse]:
        labels = await self.repo.list_all_labels()
        return [LabelResponse.model_validate(lbl) for lbl in labels]

    async def create_label(self, payload: LabelCreate) -> LabelResponse:
        existing = await self.repo.get_by_name(payload.name)
        if existing is not None:
            raise ConflictError(
                code="LABEL_ALREADY_EXISTS",
                message="A label with this name already exists in the organization.",
            )
        label = TaskLabel(
            organization_id=self.organization_id,
            name=payload.name.strip(),
            color=payload.color,
            description=payload.description.strip() if payload.description else None,
        )
        await self.repo.create(label)
        return LabelResponse.model_validate(label)

    async def update_label(self, label_id: UUID, payload: LabelUpdate) -> LabelResponse:
        label = await self.repo.get_by_id(label_id)
        if label is None:
            raise NotFoundError(code="LABEL_NOT_FOUND", message="Label not found.")

        if payload.name is not None:
            duplicate = await self.repo.get_by_name(payload.name)
            if duplicate is not None and duplicate.id != label.id:
                raise ConflictError(
                    code="LABEL_ALREADY_EXISTS",
                    message="A label with this name already exists.",
                )
            label.name = payload.name.strip()

        if payload.color is not None:
            label.color = payload.color
        if payload.description is not None:
            label.description = payload.description.strip() or None

        await self.session.flush()
        return LabelResponse.model_validate(label)

    async def delete_label(self, label_id: UUID) -> None:
        label = await self.repo.get_by_id(label_id)
        if label is None:
            raise NotFoundError(code="LABEL_NOT_FOUND", message="Label not found.")
        await self.repo.delete_label(label)

    async def assign_to_task(self, task_id: UUID, label_id: UUID, actor_id: UUID) -> None:
        task = await self.tasks.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        label = await self.repo.get_by_id(label_id)
        if label is None:
            raise NotFoundError(code="LABEL_NOT_FOUND", message="Label not found.")

        await self.repo.assign_to_task(task_id, label_id)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_LABEL_ADDED",
            metadata_json={"label_name": label.name},
        )

    async def remove_from_task(self, task_id: UUID, label_id: UUID, actor_id: UUID) -> None:
        task = await self.tasks.get_by_id(task_id)
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Task not found.")
        label = await self.repo.get_by_id(label_id)
        if label is None:
            raise NotFoundError(code="LABEL_NOT_FOUND", message="Label not found.")

        await self.repo.remove_from_task(task_id, label_id)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_LABEL_REMOVED",
            metadata_json={"label_name": label.name},
        )

