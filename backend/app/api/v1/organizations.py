from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.core.exceptions import ConflictError, NotFoundError
from app.domain.enums import MembershipRole
from app.repositories.audit import ActivityLogRepository
from app.repositories.organization import MembershipRepository
from app.schemas.organization import MemberRoleUpdateRequest, OrganizationMemberResponse

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/members", response_model=list[OrganizationMemberResponse])
async def list_organization_members(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[OrganizationMemberResponse]:
    rows = await MembershipRepository(session).list_organization_members(auth.organization.id)
    return [
        OrganizationMemberResponse(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=membership.role,
            avatar_url=user.avatar_url,
        )
        for user, membership in rows
    ]


@router.patch("/members/{user_id}/role", response_model=OrganizationMemberResponse)
async def update_member_role(
    user_id: UUID,
    payload: MemberRoleUpdateRequest,
    auth: AuthContext = Depends(require_roles(MembershipRole.OWNER)),
    session: AsyncSession = Depends(get_db_session),
) -> OrganizationMemberResponse:
    if user_id == auth.user.id:
        raise ConflictError(
            code="CANNOT_CHANGE_OWN_ROLE",
            message="You cannot change your own organization role.",
        )
    repo = MembershipRepository(session)
    membership = await repo.get_user_membership(user_id, auth.organization.id)
    if membership is None:
        raise NotFoundError(
            code="MEMBER_NOT_FOUND",
            message="Organization member not found.",
        )
    membership.role = payload.role.value
    await session.flush()
    await ActivityLogRepository(session, auth.organization.id).record(
        actor_id=auth.user.id,
        entity_type="ORGANIZATION",
        entity_id=auth.organization.id,
        action="MEMBER_ROLE_UPDATED",
        metadata_json={"target_user_id": str(user_id), "role": payload.role.value},
    )
    rows = await repo.list_organization_members(auth.organization.id)
    for user, m in rows:
        if user.id == user_id:
            return OrganizationMemberResponse(
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                role=m.role,
                avatar_url=user.avatar_url,
            )
    raise NotFoundError(code="MEMBER_NOT_FOUND", message="Organization member not found.")

