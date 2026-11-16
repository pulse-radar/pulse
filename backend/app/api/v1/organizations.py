from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.core.exceptions import ConflictError, NotFoundError
from app.domain.enums import MembershipRole
from app.integrations.storage.local import get_storage_provider
from app.integrations.whatsapp.registry import get_whatsapp_gateway
from app.models.organization import Membership
from app.models.user import User, WhatsAppVerification
from app.repositories.audit import ActivityLogRepository
from app.repositories.organization import MembershipRepository
from app.schemas.organization import (
    MemberProfileUpdate,
    MemberProfileUpdated,
    MemberRoleUpdateRequest,
    OrganizationMemberResponse,
    OrganizationUpdateRequest,
)
from app.services.member_profile import ADMIN_ROLES, AVATAR_MAX_BYTES, MemberProfileService
from app.services.whatsapp import mask_phone

router = APIRouter(prefix="/organizations", tags=["organizations"])


async def _pending_reply_users(session: AsyncSession, user_ids: list[UUID]) -> set[UUID]:
    if not user_ids:
        return set()
    rows = await session.execute(
        select(WhatsAppVerification.user_id).where(
            WhatsAppVerification.user_id.in_(user_ids),
            WhatsAppVerification.method == "REPLY",
            WhatsAppVerification.used_at.is_(None),
            WhatsAppVerification.expires_at > datetime.now(UTC),
        )
    )
    return {r[0] for r in rows}


def _member_out(
    user: User, membership: Membership, auth: AuthContext, pending: set[UUID]
) -> OrganizationMemberResponse:
    confirmed = bool(user.whatsapp_phone) and user.whatsapp_verified_at is not None
    sees_full = auth.role in ADMIN_ROLES or auth.user.id == user.id
    whatsapp = user.whatsapp_phone if confirmed else None
    return OrganizationMemberResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=membership.role,
        avatar_url=user.avatar_url,
        phone=user.phone if sees_full else mask_phone(user.phone),
        department=membership.department,
        whatsapp=whatsapp if sees_full else mask_phone(whatsapp),
        whatsapp_status="confirmed" if confirmed else ("pending" if user.id in pending else "none"),
    )


async def _one(session: AsyncSession, auth: AuthContext, user_id: UUID) -> OrganizationMemberResponse:
    user, membership = await MemberProfileService(session, auth.organization.id).member(user_id)
    return _member_out(user, membership, auth, await _pending_reply_users(session, [user_id]))


@router.patch("/current")
async def update_current_organization(
    payload: OrganizationUpdateRequest,
    auth: AuthContext = Depends(require_roles(MembershipRole.OWNER, MembershipRole.ADMIN)),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    name = payload.name.strip()
    auth.organization.name = name
    await session.flush()
    await ActivityLogRepository(session, auth.organization.id).record(
        actor_id=auth.user.id,
        entity_type="ORGANIZATION",
        entity_id=auth.organization.id,
        action="ORGANIZATION_UPDATED",
        metadata_json={"name": name},
    )
    return {
        "id": str(auth.organization.id),
        "name": auth.organization.name,
        "slug": auth.organization.slug,
        "role": auth.role,
    }


@router.get("/members", response_model=list[OrganizationMemberResponse])
async def list_organization_members(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[OrganizationMemberResponse]:
    rows = await MembershipRepository(session).list_organization_members(auth.organization.id)
    pending = await _pending_reply_users(session, [u.id for u, _ in rows])
    return [_member_out(user, membership, auth, pending) for user, membership in rows]


@router.patch("/members/{user_id}/profile", response_model=MemberProfileUpdated)
async def update_member_profile(
    user_id: UUID,
    payload: MemberProfileUpdate,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> MemberProfileUpdated:
    svc = MemberProfileService(session, auth.organization.id, get_whatsapp_gateway())
    result = await svc.update(
        actor=auth.user, actor_role=auth.role, target_id=user_id, **payload.model_dump(exclude_unset=True)
    )
    return MemberProfileUpdated(member=await _one(session, auth, user_id), invite_sent=result["invite_sent"])


@router.post("/members/{user_id}/whatsapp/resend")
async def resend_member_whatsapp_invite(
    user_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    sent = await MemberProfileService(session, auth.organization.id, get_whatsapp_gateway()).resend_invite(
        auth.user, auth.role, user_id
    )
    return {"invite_sent": sent}


@router.post("/members/{user_id}/avatar", response_model=OrganizationMemberResponse)
async def upload_member_avatar(
    user_id: UUID,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> OrganizationMemberResponse:
    raw = await file.read(AVATAR_MAX_BYTES + 1)
    await MemberProfileService(session, auth.organization.id).set_avatar(
        actor_id=auth.user.id, actor_role=auth.role, target_id=user_id, raw=raw, storage=get_storage_provider()
    )
    return await _one(session, auth, user_id)


@router.delete("/members/{user_id}/avatar", response_model=OrganizationMemberResponse)
async def delete_member_avatar(
    user_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> OrganizationMemberResponse:
    await MemberProfileService(session, auth.organization.id).remove_avatar(
        actor_id=auth.user.id, actor_role=auth.role, target_id=user_id, storage=get_storage_provider()
    )
    return await _one(session, auth, user_id)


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
    return await _one(session, auth, user_id)
