import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, PulseError
from app.core.security import hash_password
from app.models.invitation import Invitation
from app.models.organization import Membership
from app.models.team import Team
from app.models.user import User
from app.repositories.audit import ActivityLogRepository
from app.repositories.organization import MembershipRepository, OrganizationRepository
from app.repositories.team import InvitationRepository, TeamRepository
from app.repositories.user import UserRepository
from app.schemas.auth import TokenResponse
from app.schemas.team import (
    InvitationAcceptRequest,
    InvitationCreate,
    InvitationInfoResponse,
    InvitationResponse,
    TeamCreate,
    TeamMemberAdd,
    TeamMemberResponse,
    TeamResponse,
    TeamUpdate,
)
from app.services.auth import AuthService


def _hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _compute_invite_status(inv: Invitation, now: datetime) -> str:
    if inv.accepted_at is not None:
        return "ACCEPTED"
    if inv.revoked_at is not None:
        return "REVOKED"
    if _ensure_utc(inv.expires_at) <= now:
        return "EXPIRED"
    return "PENDING"


class TeamService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id
        self.repo = TeamRepository(session, organization_id)
        self.memberships = MembershipRepository(session)
        self.audit = ActivityLogRepository(session, organization_id)

    async def list_teams(self) -> list[TeamResponse]:
        teams = await self.repo.list_teams()
        members_map = await self.repo.list_members_for_teams([t.id for t in teams])
        return [
            TeamResponse(
                id=t.id,
                organization_id=t.organization_id,
                name=t.name,
                description=t.description,
                created_at=t.created_at,
                members=[
                    TeamMemberResponse(
                        user_id=user.id,
                        full_name=user.full_name,
                        email=user.email,
                        role=tm.role,
                    )
                    for user, tm in members_map.get(t.id, [])
                ],
            )
            for t in teams
        ]

    async def create_team(self, payload: TeamCreate, actor_id: UUID) -> TeamResponse:
        team = Team(
            organization_id=self.organization_id,
            name=payload.name.strip(),
            description=payload.description.strip() if payload.description else None,
        )
        await self.repo.create(team)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TEAM",
            entity_id=team.id,
            action="TEAM_CREATED",
            metadata_json={"name": team.name},
        )
        return TeamResponse(
            id=team.id,
            organization_id=team.organization_id,
            name=team.name,
            description=team.description,
            created_at=team.created_at,
            members=[],
        )

    async def update_team(self, team_id: UUID, payload: TeamUpdate) -> TeamResponse:
        team = await self.repo.get_by_id(team_id)
        if team is None:
            raise NotFoundError(code="TEAM_NOT_FOUND", message="Team not found.")
        if payload.name is not None:
            team.name = payload.name.strip()
        if payload.description is not None:
            team.description = payload.description.strip() or None
        await self.session.flush()
        teams = await self.list_teams()
        return next(t for t in teams if t.id == team.id)

    async def delete_team(self, team_id: UUID) -> None:
        team = await self.repo.get_by_id(team_id)
        if team is None:
            raise NotFoundError(code="TEAM_NOT_FOUND", message="Team not found.")
        await self.repo.delete_team(team)

    async def add_member(self, team_id: UUID, payload: TeamMemberAdd, actor_id: UUID) -> TeamResponse:
        team = await self.repo.get_by_id(team_id)
        if team is None:
            raise NotFoundError(code="TEAM_NOT_FOUND", message="Team not found.")

        membership = await self.memberships.get_user_membership(payload.user_id, self.organization_id)
        if membership is None:
            raise NotFoundError(
                code="MEMBER_NOT_IN_ORG",
                message="User is not an active member of this organization.",
            )

        existing = await self.repo.get_member(team_id, payload.user_id)
        if existing is not None:
            raise ConflictError(code="TEAM_MEMBER_EXISTS", message="User is already in this team.")

        await self.repo.add_member(team_id, payload.user_id, payload.role)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TEAM",
            entity_id=team_id,
            action="TEAM_MEMBER_ADDED",
            metadata_json={"user_id": str(payload.user_id)},
        )
        teams = await self.list_teams()
        return next(t for t in teams if t.id == team_id)

    async def remove_member(self, team_id: UUID, user_id: UUID, actor_id: UUID) -> TeamResponse:
        team = await self.repo.get_by_id(team_id)
        if team is None:
            raise NotFoundError(code="TEAM_NOT_FOUND", message="Team not found.")
        await self.repo.remove_member(team_id, user_id)
        await self.audit.record(
            actor_id=actor_id,
            entity_type="TEAM",
            entity_id=team_id,
            action="TEAM_MEMBER_REMOVED",
            metadata_json={"user_id": str(user_id)},
        )
        teams = await self.list_teams()
        return next(t for t in teams if t.id == team_id)


class InvitationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = InvitationRepository(session)
        self.users = UserRepository(session)
        self.orgs = OrganizationRepository(session)
        self.memberships = MembershipRepository(session)

    async def list_for_org(self, organization_id: UUID) -> list[InvitationResponse]:
        items = await self.repo.list_for_org(organization_id)
        now = datetime.now(UTC)
        return [
            InvitationResponse(
                id=inv.id,
                organization_id=inv.organization_id,
                email=inv.email,
                role=inv.role,
                expires_at=inv.expires_at,
                accepted_at=inv.accepted_at,
                revoked_at=inv.revoked_at,
                created_at=inv.created_at,
                status=_compute_invite_status(inv, now),
            )
            for inv in items
        ]

    async def create_invitation(
        self,
        organization_id: UUID,
        payload: InvitationCreate,
        actor_id: UUID,
    ) -> InvitationResponse:
        email = payload.email.strip().lower()
        existing_user = await self.users.get_by_email(email)
        if existing_user is not None:
            existing_membership = await self.memberships.get_user_membership(
                existing_user.id, organization_id
            )
            if existing_membership is not None:
                raise ConflictError(
                    code="ALREADY_ORGANIZATION_MEMBER",
                    message="This user is already an active member of the organization.",
                )

        raw_token = secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        inv = Invitation(
            organization_id=organization_id,
            email=email,
            role=payload.role.value,
            token_hash=_hash_invite_token(raw_token),
            invited_by=actor_id,
            expires_at=now + timedelta(hours=payload.expires_in_hours),
        )
        await self.repo.create(inv)
        await ActivityLogRepository(self.session, organization_id).record(
            actor_id=actor_id,
            entity_type="INVITATION",
            entity_id=inv.id,
            action="INVITATION_CREATED",
            metadata_json={"email": email, "role": inv.role},
        )
        return InvitationResponse(
            id=inv.id,
            organization_id=inv.organization_id,
            email=inv.email,
            role=inv.role,
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
            status="PENDING",
            invite_token=raw_token,
        )

    async def revoke_invitation(
        self,
        organization_id: UUID,
        invitation_id: UUID,
        actor_id: UUID,
    ) -> InvitationResponse:
        inv = await self.repo.get_by_id_for_org(invitation_id, organization_id)
        if inv is None:
            raise NotFoundError(code="INVITATION_NOT_FOUND", message="Invitation not found.")
        if inv.accepted_at is not None:
            raise ConflictError(
                code="INVITATION_ALREADY_ACCEPTED",
                message="Accepted invitations cannot be revoked.",
            )
        inv.revoked_at = datetime.now(UTC)
        await self.session.flush()
        await ActivityLogRepository(self.session, organization_id).record(
            actor_id=actor_id,
            entity_type="INVITATION",
            entity_id=inv.id,
            action="INVITATION_REVOKED",
            metadata_json={"email": inv.email},
        )
        return InvitationResponse(
            id=inv.id,
            organization_id=inv.organization_id,
            email=inv.email,
            role=inv.role,
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
            status="REVOKED",
        )

    async def get_invitation_info(self, raw_token: str) -> InvitationInfoResponse:
        inv = await self.repo.get_by_token_hash(_hash_invite_token(raw_token))
        if inv is None:
            raise NotFoundError(code="INVITATION_NOT_FOUND", message="Invitation not found.")
        org = await self.orgs.get_by_id(inv.organization_id)
        if org is None:
            raise NotFoundError(code="ORGANIZATION_NOT_FOUND", message="Organization not found.")
        return InvitationInfoResponse(
            organization_name=org.name,
            email=inv.email,
            role=inv.role,
            expires_at=inv.expires_at,
            status=_compute_invite_status(inv, datetime.now(UTC)),
        )

    async def accept_invitation(self, payload: InvitationAcceptRequest) -> TokenResponse:
        inv = await self.repo.get_by_token_hash(_hash_invite_token(payload.token))
        if inv is None:
            raise NotFoundError(code="INVITATION_NOT_FOUND", message="Invalid invitation token.")

        now = datetime.now(UTC)
        status = _compute_invite_status(inv, now)
        if status == "ACCEPTED":
            raise ConflictError(code="INVITATION_ALREADY_USED", message="Invitation has already been accepted.")
        if status == "REVOKED":
            raise ConflictError(code="INVITATION_REVOKED", message="Invitation has been revoked.")
        if status == "EXPIRED":
            raise ConflictError(code="INVITATION_EXPIRED", message="Invitation has expired.")

        org = await self.orgs.get_by_id(inv.organization_id)
        if org is None or not org.is_active:
            raise NotFoundError(code="ORGANIZATION_NOT_FOUND", message="Organization is inactive.")

        user = await self.users.get_by_email(inv.email)
        if user is None:
            if not payload.full_name or not payload.password:
                raise PulseError(
                    code="USER_DETAILS_REQUIRED",
                    message="Full name and password are required to complete registration.",
                    status_code=422,
                )
            user = User(
                email=inv.email,
                full_name=payload.full_name.strip(),
                password_hash=hash_password(payload.password),
                is_active=True,
                is_verified=True,
            )
            await self.users.add(user)

        existing_membership = await self.memberships.get_user_membership(user.id, org.id)
        if existing_membership is None:
            membership = Membership(
                user_id=user.id,
                organization_id=org.id,
                role=inv.role,
                is_active=True,
            )
            await self.memberships.add(membership)
            role = inv.role
        else:
            role = existing_membership.role

        inv.accepted_at = now
        await self.session.flush()
        await ActivityLogRepository(self.session, org.id).record(
            actor_id=user.id,
            entity_type="INVITATION",
            entity_id=inv.id,
            action="INVITATION_ACCEPTED",
            metadata_json={"email": inv.email, "role": role},
        )
        return AuthService._build_token_response(user, org, role)

