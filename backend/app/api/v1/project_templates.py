"""Project templates: list, create a project from one, save a project as one."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.services.project_templates import (
    InstantiateRequest,
    ProjectTemplateService,
    SaveAsTemplateRequest,
    TemplateOut,
)

router = APIRouter(prefix="/project-templates", tags=["project-templates"])
managers = require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("", response_model=list[TemplateOut])
async def list_templates(
    auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> list[TemplateOut]:
    return await ProjectTemplateService(session, auth.organization.id).list()


@router.post("/instantiate", status_code=201)
async def create_project_from_template(
    payload: InstantiateRequest, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> dict:
    project_id = await ProjectTemplateService(session, auth.organization.id).instantiate(payload, auth.user.id)
    return {"project_id": str(project_id)}


@router.post("", response_model=TemplateOut, status_code=201)
async def save_project_as_template(
    payload: SaveAsTemplateRequest, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> TemplateOut:
    return await ProjectTemplateService(session, auth.organization.id).save_from_project(payload, auth.user.id)


@router.delete("/{template_id}", status_code=204)
async def delete_template(
    template_id: str, auth: AuthContext = Depends(managers), session: AsyncSession = Depends(get_db_session)
) -> Response:
    await ProjectTemplateService(session, auth.organization.id).delete(template_id)
    return Response(status_code=204)
