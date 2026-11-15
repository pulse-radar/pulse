from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invitation import Invitation
from app.models.team import Team, TeamMember
from app.models.user import User
from app.repositories.base import TenantRepository


class TeamRepository(TenantRepository[Team]):
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        super().__init__(session, Team, organization_id)

    async def list_teams(self) -> list[Team]:
        result = await self.session.execute(
            select(Team)
            .where(Team.organization_id == self.organization_id)
            .order_by(Team.name.asc())
        )
        return list(result.scalars().all())

    async def create(self, team: Team) -> Team:
        self.session.add(team)
        await self.session.flush()
        return team

    async def delete_team(self, team: Team) -> None:
        await self.session.delete(team)
        await self.session.flush()

    async def list_members_for_teams(self, team_ids: list[UUID]) -> dict[UUID, list[tuple[User, TeamMember]]]:
        if not team_ids:
            return {}
        result = await self.session.execute(
            select(TeamMember, User)
            .join(User, User.id == TeamMember.user_id)
            .where(
                TeamMember.organization_id == self.organization_id,
                TeamMember.team_id.in_(team_ids),
            )
            .order_by(User.full_name.asc())
        )
        grouped: dict[UUID, list[tuple[User, TeamMember]]] = {tid: [] for tid in team_ids}
        for tm, user in result.all():
            grouped.setdefault(tm.team_id, []).append((user, tm))
        return grouped

    async def get_member(self, team_id: UUID, user_id: UUID) -> TeamMember | None:
        result = await self.session.execute(
            select(TeamMember).where(
                TeamMember.organization_id == self.organization_id,
                TeamMember.team_id == team_id,
                TeamMember.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def add_member(self, team_id: UUID, user_id: UUID, role: str) -> TeamMember:
        member = TeamMember(
            organization_id=self.organization_id,
            team_id=team_id,
            user_id=user_id,
            role=role,
        )
        self.session.add(member)
        await self.session.flush()
        return member

    async def remove_member(self, team_id: UUID, user_id: UUID) -> None:
        await self.session.execute(
            delete(TeamMember).where(
                TeamMember.organization_id == self.organization_id,
                TeamMember.team_id == team_id,
                TeamMember.user_id == user_id,
            )
        )
        await self.session.flush()


class InvitationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, invitation: Invitation) -> Invitation:
        self.session.add(invitation)
        await self.session.flush()
        return invitation

    async def get_by_id_for_org(self, invitation_id: UUID, organization_id: UUID) -> Invitation | None:
        result = await self.session.execute(
            select(Invitation).where(
                Invitation.id == invitation_id,
                Invitation.organization_id == organization_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_token_hash(self, token_hash: str) -> Invitation | None:
        result = await self.session.execute(
            select(Invitation).where(Invitation.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def list_for_org(self, organization_id: UUID) -> list[Invitation]:
        result = await self.session.execute(
            select(Invitation)
            .where(Invitation.organization_id == organization_id)
            .order_by(Invitation.created_at.desc())
        )
        return list(result.scalars().all())

