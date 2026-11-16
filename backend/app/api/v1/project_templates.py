"""Templates: list, use, save from a project/task, edit, duplicate, archive."""

from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError
from app.domain.enums import MembershipRole
from app.services.project_templates import (
    InstantiateRequest,
    InstantiateTaskRequest,
    ProjectTemplateService,
    SaveAsTemplateRequest,
    SaveTaskAsTemplateRequest,
    TemplateOut,
    TemplateUpdate,
)

router = APIRouter(prefix="/project-templates", tags=["templates"])
managers = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


def _svc(session: AsyncSession, auth: AuthContext) -> ProjectTemplateService:
    return ProjectTemplateService(session, auth.organization.id)


@router.get("", response_model=list[TemplateOut])
async def list_templates(
    kind: Literal["PROJECT", "TASK"] = "PROJECT",
    include_archived: bool = False,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[TemplateOut]:
    return await _svc(session, auth).list(kind, include_archived)


@router.post("/instantiate", status_code=201)
async def create_project_from_template(
    payload: InstantiateRequest, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> dict:
    return {"project_id": str(await _svc(session, auth).instantiate(payload, auth.user.id))}


@router.post("/instantiate-task", status_code=201)
async def create_task_from_template(
    payload: InstantiateTaskRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    if auth.role == MembershipRole.VIEWER.value:
        raise ForbiddenError(code="INSUFFICIENT_PERMISSIONS", message="Seu acesso é somente leitura.")
    return {"task_id": str(await _svc(session, auth).instantiate_task(payload, auth.user.id))}


@router.post("", response_model=TemplateOut, status_code=201)
async def save_project_as_template(
    payload: SaveAsTemplateRequest, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> TemplateOut:
    return await _svc(session, auth).save_from_project(payload, auth.user.id)


@router.post("/from-task", response_model=TemplateOut, status_code=201)
async def save_task_as_template(
    payload: SaveTaskAsTemplateRequest,
    auth: AuthContext = Depends(managers),
    session: AsyncSession = Depends(get_db_session),
) -> TemplateOut:
    return await _svc(session, auth).save_from_task(payload, auth.user.id)


@router.patch("/{template_id}", response_model=TemplateOut)
async def update_template(
    template_id: str,
    payload: TemplateUpdate,
    auth: AuthContext = Depends(managers),
    session: AsyncSession = Depends(get_db_session),
) -> TemplateOut:
    return await _svc(session, auth).update(template_id, payload, auth.user.id)


@router.post("/{template_id}/duplicate", response_model=TemplateOut, status_code=201)
async def duplicate_template(
    template_id: str, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> TemplateOut:
    return await _svc(session, auth).duplicate(template_id, auth.user.id)


@router.post("/{template_id}/archive", response_model=TemplateOut)
async def archive_template(
    template_id: str, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> TemplateOut:
    return await _svc(session, auth).set_archived(template_id, True, auth.user.id)


@router.post("/{template_id}/unarchive", response_model=TemplateOut)
async def unarchive_template(
    template_id: str, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> TemplateOut:
    return await _svc(session, auth).set_archived(template_id, False, auth.user.id)


@router.delete("/{template_id}", status_code=204)
async def delete_template(
    template_id: str, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> Response:
    """Same contract as before (204), but the template is archived, never destroyed."""
    await _svc(session, auth).set_archived(template_id, True, auth.user.id)
    return Response(status_code=204)
