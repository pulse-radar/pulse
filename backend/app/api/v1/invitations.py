from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_roles
from app.api.v1.auth import _set_auth_cookies
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.schemas.auth import TokenResponse
from app.schemas.team import (
    InvitationAcceptRequest,
    InvitationCreate,
    InvitationInfoResponse,
    InvitationResponse,
)
from app.services.team import InvitationService

router = APIRouter(prefix="/invitations", tags=["invitations"])

MANAGE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN)


@router.get("", response_model=list[InvitationResponse])
async def list_invitations(
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> list[InvitationResponse]:
    return await InvitationService(session).list_for_org(auth.organization.id)


@router.post("", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    payload: InvitationCreate,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> InvitationResponse:
    return await InvitationService(session).create_invitation(
        organization_id=auth.organization.id,
        payload=payload,
        actor_id=auth.user.id,
    )


@router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invitation_id: UUID,
    auth: AuthContext = Depends(require_roles(*MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await InvitationService(session).revoke_invitation(
        organization_id=auth.organization.id,
        invitation_id=invitation_id,
        actor_id=auth.user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/info", response_model=InvitationInfoResponse)
async def get_invitation_info(
    token: str = Query(min_length=10, max_length=256),
    session: AsyncSession = Depends(get_db_session),
) -> InvitationInfoResponse:
    return await InvitationService(session).get_invitation_info(token)


@router.post("/accept", response_model=TokenResponse)
async def accept_invitation(
    payload: InvitationAcceptRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    tokens = await InvitationService(session).accept_invitation(payload)
    _set_auth_cookies(response, tokens, remember_me=True)
    return tokens

