"""Attachments for tasks, task comments and projects.

Bytes go to the existing StorageProvider (local in development, Cloudflare R2 in
production); PostgreSQL keeps only metadata. Access is always checked against the
current workspace; knowing a storage key or URL is never enough to read a file.
"""

import hashlib
import uuid
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, PulseError
from app.integrations.storage.base import StorageError, StorageProvider
from app.models.project import Project
from app.models.task import Task, TaskAttachment, TaskComment
from app.models.user import User
from app.repositories.audit import ActivityLogRepository
from app.services.attachment_validation import ALLOWED, IMAGE_KINDS, validate_attachment

ADMIN_ROLES = ("OWNER", "ADMIN")
MAX_PER_ENTITY = 100


class AttachmentOut(BaseModel):
    id: UUID
    file_name: str
    content_type: str
    extension: str | None
    size_bytes: int
    is_image: bool
    task_id: UUID | None
    comment_id: UUID | None
    project_id: UUID | None
    uploaded_by: UUID | None
    uploaded_by_name: str | None
    created_at: datetime
    can_delete: bool


def _is_image(a: TaskAttachment) -> bool:
    kind = ALLOWED.get((a.extension or "").lower(), ("", ""))[0]
    return kind in IMAGE_KINDS


class AttachmentService:
    def __init__(
        self,
        session: AsyncSession,
        organization_id: UUID,
        storage: StorageProvider,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.storage = storage
        self.settings = settings or get_settings()
        self.audit = ActivityLogRepository(session, organization_id)

    # ------------------------------------------------------------ ownership
    async def _task(self, task_id: UUID) -> Task:
        task = await self.session.scalar(select(Task).where(Task.id == task_id, Task.organization_id == self.organization_id))
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Tarefa não encontrada.")
        return task

    async def _project(self, project_id: UUID) -> Project:
        project = await self.session.scalar(
            select(Project).where(Project.id == project_id, Project.organization_id == self.organization_id)
        )
        if project is None:
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Projeto não encontrado.")
        return project

    async def _comment(self, task_id: UUID, comment_id: UUID) -> TaskComment:
        comment = await self.session.scalar(
            select(TaskComment).where(
                TaskComment.id == comment_id,
                TaskComment.task_id == task_id,
                TaskComment.organization_id == self.organization_id,
            )
        )
        if comment is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Comentário não encontrado.")
        return comment

    async def get(self, attachment_id: UUID) -> TaskAttachment:
        att = await self.session.scalar(
            select(TaskAttachment).where(
                TaskAttachment.id == attachment_id,
                TaskAttachment.organization_id == self.organization_id,
                TaskAttachment.deleted_at.is_(None),
            )
        )
        if att is None:
            raise NotFoundError(code="ATTACHMENT_NOT_FOUND", message="Anexo não encontrado.")
        return att

    # ---------------------------------------------------------------- read
    async def _out(self, rows: list[TaskAttachment], actor_id: UUID, actor_role: str) -> list[AttachmentOut]:
        uploader_ids = {a.uploaded_by for a in rows if a.uploaded_by}
        names = (
            dict((await self.session.execute(select(User.id, User.full_name).where(User.id.in_(uploader_ids)))).all())
            if uploader_ids
            else {}
        )
        return [
            AttachmentOut(
                id=a.id,
                file_name=a.file_name,
                content_type=a.content_type,
                extension=a.extension,
                size_bytes=a.size_bytes,
                is_image=_is_image(a),
                task_id=a.task_id,
                comment_id=a.comment_id,
                project_id=a.project_id,
                uploaded_by=a.uploaded_by,
                uploaded_by_name=names.get(a.uploaded_by),
                created_at=a.created_at,
                can_delete=actor_role in ADMIN_ROLES or a.uploaded_by == actor_id,
            )
            for a in rows
        ]

    async def list_for_task(self, task_id: UUID, actor_id: UUID, actor_role: str) -> list[AttachmentOut]:
        await self._task(task_id)
        rows = list(
            (
                await self.session.execute(
                    select(TaskAttachment)
                    .where(
                        TaskAttachment.organization_id == self.organization_id,
                        TaskAttachment.task_id == task_id,
                        TaskAttachment.deleted_at.is_(None),
                    )
                    .order_by(TaskAttachment.created_at.desc())
                )
            ).scalars()
        )
        return await self._out(rows, actor_id, actor_role)

    async def list_for_project(self, project_id: UUID, actor_id: UUID, actor_role: str) -> list[AttachmentOut]:
        await self._project(project_id)
        rows = list(
            (
                await self.session.execute(
                    select(TaskAttachment)
                    .where(
                        TaskAttachment.organization_id == self.organization_id,
                        TaskAttachment.project_id == project_id,
                        TaskAttachment.task_id.is_(None),
                        TaskAttachment.deleted_at.is_(None),
                    )
                    .order_by(TaskAttachment.created_at.desc())
                )
            ).scalars()
        )
        return await self._out(rows, actor_id, actor_role)

    # -------------------------------------------------------------- write
    async def upload(
        self,
        *,
        filename: str | None,
        content: bytes,
        actor_id: UUID,
        actor_role: str,
        task_id: UUID | None = None,
        comment_id: UUID | None = None,
        project_id: UUID | None = None,
    ) -> AttachmentOut:
        if actor_role == "VIEWER":
            raise ForbiddenError(code="INSUFFICIENT_PERMISSIONS", message="Seu acesso é somente leitura.")
        if task_id is not None:
            await self._task(task_id)
            if comment_id is not None:
                await self._comment(task_id, comment_id)
        elif project_id is not None:
            await self._project(project_id)
        else:  # pragma: no cover - routers always pass an owner
            raise PulseError(code="ATTACHMENT_OWNER_REQUIRED", message="Informe onde anexar.", status_code=422)

        valid = validate_attachment(filename, content, self.settings.attachment_max_bytes)
        digest = hashlib.sha256(content).hexdigest()

        owner_filter = (
            TaskAttachment.task_id == task_id if task_id is not None else TaskAttachment.project_id == project_id
        )
        existing = await self.session.scalar(
            select(TaskAttachment).where(
                TaskAttachment.organization_id == self.organization_id,
                owner_filter,
                TaskAttachment.comment_id.is_(None) if comment_id is None else TaskAttachment.comment_id == comment_id,
                TaskAttachment.sha256 == digest,
                TaskAttachment.deleted_at.is_(None),
            )
        )
        if existing is not None:  # same file sent twice (retry / double click): idempotent
            return (await self._out([existing], actor_id, actor_role))[0]

        count = len(
            (
                await self.session.execute(
                    select(TaskAttachment.id).where(
                        TaskAttachment.organization_id == self.organization_id,
                        owner_filter,
                        TaskAttachment.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        if count >= MAX_PER_ENTITY:
            raise PulseError(code="TOO_MANY_ATTACHMENTS", message="Limite de anexos atingido.", status_code=409)

        key = f"attachments/{self.organization_id}/{uuid.uuid4().hex}{valid.extension}"
        try:
            await self.storage.put_object(key, content, valid.mime)
        except StorageError as exc:
            raise PulseError(
                code="STORAGE_UNAVAILABLE", message="Não foi possível guardar o arquivo agora. Tente de novo.", status_code=503
            ) from exc

        att = TaskAttachment(
            organization_id=self.organization_id,
            task_id=task_id,
            comment_id=comment_id,
            project_id=project_id,
            uploaded_by=actor_id,
            file_name=valid.safe_name,
            content_type=valid.mime,
            storage_key=key,
            size_bytes=valid.size,
            sha256=digest,
            extension=valid.extension,
        )
        self.session.add(att)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK" if task_id is not None else "PROJECT",
            entity_id=task_id or project_id,
            action="ATTACHMENT_CREATED",
            metadata_json={"attachment_id": str(att.id), "file_name": att.file_name, "size": att.size_bytes},
        )
        return (await self._out([att], actor_id, actor_role))[0]

    async def read(self, attachment_id: UUID) -> tuple[TaskAttachment, bytes]:
        att = await self.get(attachment_id)
        try:
            return att, await self.storage.get_object(att.storage_key)
        except (StorageError, FileNotFoundError) as exc:
            raise NotFoundError(code="ATTACHMENT_FILE_MISSING", message="O arquivo não está mais disponível.") from exc

    async def delete(self, attachment_id: UUID, actor_id: UUID, actor_role: str) -> None:
        att = await self.get(attachment_id)
        if actor_role not in ADMIN_ROLES and att.uploaded_by != actor_id:
            raise ForbiddenError(code="INSUFFICIENT_PERMISSIONS", message="Só quem enviou ou um administrador pode remover.")
        att.deleted_at = datetime.now(UTC)
        await self.session.flush()
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TASK" if att.task_id is not None else "PROJECT",
            entity_id=att.task_id or att.project_id,
            action="ATTACHMENT_DELETED",
            metadata_json={"attachment_id": str(att.id), "file_name": att.file_name},
        )
        try:  # the record stays (audit); the bytes go away
            await self.storage.delete_object(att.storage_key)
        except Exception:  # noqa: BLE001 — an orphan object is harmless and can be swept later
            pass
