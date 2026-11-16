"""Manager panel: workload, delays and punctuality per person."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.deadline import resolve_zoneinfo
from app.domain.enums import TaskStatus
from app.models.organization import Membership, Organization
from app.models.task import Task, TaskAssignee
from app.models.team import TeamMember
from app.models.user import User

WEEK = timedelta(days=7)
MONTH = timedelta(days=30)


class PersonWorkload(BaseModel):
    user_id: UUID | None  # None = tasks without an owner
    full_name: str
    avatar_url: str | None = None
    department: str | None = None
    open: int = 0
    overdue: int = 0
    due_today: int = 0
    due_7d: int = 0
    later: int = 0  # beyond 7 days or no date
    blocked: int = 0
    done_7d: int = 0
    done_30d_with_due: int = 0
    on_time_30d: int = 0
    punctuality: int | None = None  # % on time over 30 days (None when nothing measurable)
    load: str = "ok"  # ok | attention | overloaded


class TeamWorkloadResponse(BaseModel):
    generated_at: datetime
    timezone: str
    average_open: float
    totals: PersonWorkload
    people: list[PersonWorkload]


@dataclass
class _Acc:
    open: int = 0
    overdue: int = 0
    due_today: int = 0
    due_7d: int = 0
    later: int = 0
    blocked: int = 0
    done_7d: int = 0
    done_30d_with_due: int = 0
    on_time_30d: int = 0
    task_ids: set = field(default_factory=set)


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _classify(acc: _Acc, average_open: float) -> str:
    if acc.overdue >= 3 or (acc.open >= 8 and acc.open >= 1.5 * max(average_open, 1)):
        return "overloaded"
    if acc.overdue >= 1 or (acc.open >= 5 and acc.open >= 1.2 * max(average_open, 1)):
        return "attention"
    return "ok"


def _to_out(acc: _Acc, **ident) -> PersonWorkload:
    punctuality = round(100 * acc.on_time_30d / acc.done_30d_with_due) if acc.done_30d_with_due else None
    return PersonWorkload(
        **ident,
        open=acc.open,
        overdue=acc.overdue,
        due_today=acc.due_today,
        due_7d=acc.due_7d,
        later=acc.later,
        blocked=acc.blocked,
        done_7d=acc.done_7d,
        done_30d_with_due=acc.done_30d_with_due,
        on_time_30d=acc.on_time_30d,
        punctuality=punctuality,
    )


class TeamWorkloadService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id

    async def compute(self, *, team_id: UUID | None = None, now: datetime | None = None) -> TeamWorkloadResponse:
        now = _utc(now or datetime.now(UTC))
        tz_name = (
            await self.session.scalar(
                select(Organization.default_timezone).where(Organization.id == self.organization_id)
            )
        ) or "America/Sao_Paulo"
        tz = resolve_zoneinfo(tz_name)
        today: date = now.astimezone(tz).date()

        member_q = (
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.organization_id == self.organization_id,
                Membership.is_active.is_(True),
                User.is_active.is_(True),
            )
        )
        if team_id is not None:
            member_q = member_q.where(
                User.id.in_(
                    select(TeamMember.user_id).where(
                        TeamMember.team_id == team_id, TeamMember.organization_id == self.organization_id
                    )
                )
            )
        members = (await self.session.execute(member_q)).all()
        member_ids = {u.id for u, _ in members}

        task_q = select(Task).where(
            Task.organization_id == self.organization_id,
            Task.status != TaskStatus.CANCELLED.value,
            or_(
                Task.status != TaskStatus.DONE.value,
                Task.completed_at >= now - MONTH,
            ),
        )
        if team_id is not None:
            assigned_to_team = select(TaskAssignee.task_id).where(
                TaskAssignee.organization_id == self.organization_id,
                TaskAssignee.user_id.in_(member_ids or {UUID(int=0)}),
                TaskAssignee.role == "PRIMARY",
            )
            task_q = task_q.where(or_(Task.team_id == team_id, Task.id.in_(assigned_to_team)))
        tasks = list((await self.session.execute(task_q.limit(5000))).scalars())

        owner_rows = (
            await self.session.execute(
                select(TaskAssignee.task_id, TaskAssignee.user_id).where(
                    TaskAssignee.organization_id == self.organization_id,
                    TaskAssignee.role == "PRIMARY",
                    TaskAssignee.task_id.in_([t.id for t in tasks] or [UUID(int=0)]),
                )
            )
        ).all()
        owner_of = {task_id: user_id for task_id, user_id in owner_rows}

        accs: dict[UUID | None, _Acc] = {uid: _Acc() for uid in member_ids}
        accs[None] = _Acc()
        total = _Acc()

        for t in tasks:
            owner = owner_of.get(t.id)
            if owner is not None and owner not in member_ids:
                continue  # owner outside the selected team / inactive
            acc = accs[owner]
            due_local = _utc(t.due_at).astimezone(tz) if t.due_at else None
            for a in (acc, total):
                if t.status == TaskStatus.DONE.value:
                    completed = _utc(t.completed_at) if t.completed_at else None
                    if completed and completed >= now - WEEK:
                        a.done_7d += 1
                    if completed and t.due_at is not None:
                        a.done_30d_with_due += 1
                        on_time = (
                            completed <= _utc(t.due_at)
                            if t.due_has_time
                            else completed.astimezone(tz).date() <= due_local.date()
                        )
                        a.on_time_30d += int(on_time)
                    continue
                a.open += 1
                if t.status == TaskStatus.BLOCKED.value:
                    a.blocked += 1
                if due_local is None:
                    a.later += 1
                    continue
                overdue = _utc(t.due_at) < now if t.due_has_time else due_local.date() < today
                days = (due_local.date() - today).days
                if overdue:
                    a.overdue += 1
                elif days == 0:
                    a.due_today += 1
                elif days <= 7:
                    a.due_7d += 1
                else:
                    a.later += 1

        average_open = sum(accs[u].open for u in member_ids) / len(member_ids) if member_ids else 0.0
        people: list[PersonWorkload] = []
        for user, membership in members:
            acc = accs[user.id]
            out = _to_out(
                acc,
                user_id=user.id,
                full_name=user.full_name,
                avatar_url=user.avatar_url,
                department=membership.department,
            )
            out.load = _classify(acc, average_open)
            people.append(out)
        people.sort(key=lambda p: (-p.overdue, -p.open, p.full_name))
        if accs[None].open or accs[None].done_7d:
            unassigned = _to_out(accs[None], user_id=None, full_name="Sem responsável")
            unassigned.load = "attention" if accs[None].open else "ok"
            people.append(unassigned)

        totals = _to_out(total, user_id=None, full_name="Total")
        return TeamWorkloadResponse(
            generated_at=now,
            timezone=tz_name,
            average_open=round(average_open, 1),
            totals=totals,
            people=people,
        )
