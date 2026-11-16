"""Attachments of tasks, task comments and projects (bytes in StorageProvider / R2)."""

from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.config import get_settings
from app.core.database import get_db_session
from app.integrations.storage.local import get_storage_provider
from app.services.attachments import AttachmentOut, AttachmentService

router = APIRouter(tags=["attachments"])
INLINE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf"}


def _svc(session: AsyncSession, auth: AuthContext) -> AttachmentService:
    return AttachmentService(session, auth.organization.id, get_storage_provider())


async def _read_limited(file: UploadFile) -> bytes:
    # Read one byte past the limit so oversized files are rejected without buffering everything.
    return await file.read(get_settings().attachment_max_bytes + 1)


@router.get("/tasks/{task_id}/attachments", response_model=list[AttachmentOut])
async def list_task_attachments(
    task_id: UUID, auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> list[AttachmentOut]:
    return await _svc(session, auth).list_for_task(task_id, auth.user.id, auth.role)


@router.post("/tasks/{task_id}/attachments", response_model=AttachmentOut, status_code=201)
async def upload_task_attachment(
    task_id: UUID,
    file: UploadFile = File(...),
    comment_id: UUID | None = Form(default=None),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> AttachmentOut:
    return await _svc(session, auth).upload(
        filename=file.filename,
        content=await _read_limited(file),
        actor_id=auth.user.id,
        actor_role=auth.role,
        task_id=task_id,
        comment_id=comment_id,
    )


@router.get("/projects/{project_id}/attachments", response_model=list[AttachmentOut])
async def list_project_attachments(
    project_id: UUID, auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> list[AttachmentOut]:
    return await _svc(session, auth).list_for_project(project_id, auth.user.id, auth.role)


@router.post("/projects/{project_id}/attachments", response_model=AttachmentOut, status_code=201)
async def upload_project_attachment(
    project_id: UUID,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> AttachmentOut:
    return await _svc(session, auth).upload(
        filename=file.filename,
        content=await _read_limited(file),
        actor_id=auth.user.id,
        actor_role=auth.role,
        project_id=project_id,
    )


@router.get("/attachments/{attachment_id}/download")
async def download_attachment(
    attachment_id: UUID,
    inline: bool = False,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    att, content = await _svc(session, auth).read(attachment_id)
    disposition = "inline" if inline and att.content_type in INLINE_TYPES else "attachment"
    ascii_name = att.file_name.encode("ascii", "ignore").decode() or "arquivo"
    return Response(
        content=content,
        media_type=att.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename=\"{ascii_name.replace(chr(34), '')}\"; filename*=UTF-8''{quote(att.file_name)}",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; sandbox",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.delete("/attachments/{attachment_id}", status_code=204)
async def delete_attachment(
    attachment_id: UUID, auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> Response:
    await _svc(session, auth).delete(attachment_id, auth.user.id, auth.role)
    return Response(status_code=204)
