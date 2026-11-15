from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.label import LabelCreate, LabelResponse, LabelUpdate
from app.services.label import LabelService

router = APIRouter(prefix="/labels", tags=["labels"])

WRITE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN, MembershipRole.MEMBER)
MANAGE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("", response_model=list[LabelResponse])
async def list_labels(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[LabelResponse]:
    return await LabelService(session, auth.organization.id).list_labels()


@router.post("", response_model=LabelResponse, status_code=status.HTTP_201_CREATED)
async def create_label(
    payload: LabelCreate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> LabelResponse:
    return await LabelService(session, auth.organization.id).create_label(payload)


@router.patch("/{label_id}", response_model=LabelResponse)
async def update_label(
    label_id: UUID,
    payload: LabelUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> LabelResponse:
    return await LabelService(session, auth.organization.id).update_label(label_id, payload)


@router.delete("/{label_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_label(
    label_id: UUID,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await LabelService(session, auth.organization.id).delete_label(label_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

