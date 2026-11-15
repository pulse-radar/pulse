"""Profile photos: private files served only to people who share a workspace with the owner."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.database import get_db_session
from app.core.exceptions import NotFoundError
from app.integrations.storage.base import StorageError
from app.integrations.storage.local import get_storage_provider
from app.models.organization import Membership
from app.models.user import User

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/{user_id}/avatar")
async def get_avatar(
    user_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    shares_workspace = await session.scalar(
        select(Membership.id).where(
            Membership.user_id == user_id,
            Membership.organization_id == auth.organization.id,
            Membership.is_active.is_(True),
        )
    )
    user = await session.get(User, user_id) if shares_workspace else None
    if user is None or not user.avatar_key:
        raise NotFoundError(code="AVATAR_NOT_FOUND", message="Sem foto.")
    try:
        content = await get_storage_provider().get_object(user.avatar_key)
    except (StorageError, FileNotFoundError) as exc:
        raise NotFoundError(code="AVATAR_NOT_FOUND", message="Sem foto.") from exc
    return Response(
        content=content,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=604800, immutable", "X-Content-Type-Options": "nosniff"},
    )
