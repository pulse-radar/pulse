from uuid import UUID

from pydantic import BaseModel

from app.domain.enums import MembershipRole


class OrganizationMemberResponse(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    role: str
    avatar_url: str | None = None


class MemberRoleUpdateRequest(BaseModel):
    role: MembershipRole

