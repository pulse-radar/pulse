from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.domain.enums import MembershipRole


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class TeamMemberAdd(BaseModel):
    user_id: UUID
    role: str = Field(default="MEMBER", max_length=32)


class TeamMemberResponse(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    role: str


class TeamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    description: str | None = None
    created_at: datetime
    members: list[TeamMemberResponse] = []


class InvitationCreate(BaseModel):
    email: EmailStr
    role: MembershipRole = MembershipRole.MEMBER
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class InvitationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    email: EmailStr
    role: str
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
    status: str  # PENDING | ACCEPTED | REVOKED | EXPIRED
    invite_token: str | None = None  # Returned only at creation/resend


class InvitationInfoResponse(BaseModel):
    organization_name: str
    email: EmailStr
    role: str
    expires_at: datetime
    status: str


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=16)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    password: str | None = Field(default=None, min_length=8, max_length=128)

