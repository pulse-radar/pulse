from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import MembershipRole


class OrganizationMemberResponse(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    role: str
    avatar_url: str | None = None
    phone: str | None = None
    department: str | None = None
    # Full number for admins and for the person; masked for everyone else.
    whatsapp: str | None = None
    whatsapp_status: Literal["none", "pending", "confirmed"] = "none"


class MemberRoleUpdateRequest(BaseModel):
    role: MembershipRole


class MemberProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=25)
    department: str | None = Field(default=None, max_length=120)
    # Admins only, for someone else: "" removes; a number sends the "SIM" confirmation.
    whatsapp: str | None = Field(default=None, max_length=25)


class MemberProfileUpdated(BaseModel):
    member: OrganizationMemberResponse
    invite_sent: bool | None = None


class OrganizationUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
