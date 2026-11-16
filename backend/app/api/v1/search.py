"""Global search (Ctrl+K): tasks, projects and people of the current workspace."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.database import get_db_session
from app.models.organization import Membership
from app.models.project import Project
from app.models.task import Task, TaskAssignee
from app.models.user import User

router = APIRouter(prefix="/search", tags=["search"])

_ACCENTED = "áàâãäéèêëíìîïóòôõöúùûüçñ"
_PLAIN = "aaaaaeeeeiiiiooooouuuucn"


class SearchHit(BaseModel):
    id: UUID
    title: str
    subtitle: str | None = None
    status: str | None = None
    color: str | None = None
    avatar_url: str | None = None


class SearchResponse(BaseModel):
    tasks: list[SearchHit]
    projects: list[SearchHit]
    people: list[SearchHit]


def _fold_py(text: str) -> str:
    return text.lower().translate(str.maketrans(_ACCENTED, _PLAIN))


def _folded(column, dialect: str):
    """Lowercase without accents in SQL (Postgres translate; SQLite: lower only)."""
    lowered = func.lower(column)
    return func.translate(lowered, _ACCENTED, _PLAIN) if dialect == "postgresql" else lowered


@router.get("", response_model=SearchResponse)
async def search(
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=6, ge=1, le=20),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> SearchResponse:
    dialect = session.bind.dialect.name if session.bind is not None else ""
    term = q.strip()
    needle = _fold_py(term) if dialect == "postgresql" else term.lower()
    like = f"%{needle.replace('%', '').replace('_', '')}%"
    org = auth.organization.id

    task_rows = (
        await session.execute(
            select(Task, Project.name, User.full_name)
            .outerjoin(Project, Project.id == Task.project_id)
            .outerjoin(TaskAssignee, (TaskAssignee.task_id == Task.id) & (TaskAssignee.role == "PRIMARY"))
            .outerjoin(User, User.id == TaskAssignee.user_id)
            .where(
                Task.organization_id == org,
                or_(_folded(Task.title, dialect).like(like), _folded(func.coalesce(Task.description, ""), dialect).like(like)),
            )
            .order_by((Task.status == "DONE").asc(), Task.due_at.asc().nulls_last())
            .limit(limit)
        )
    ).all()
    project_rows = (
        await session.execute(
            select(Project)
            .where(Project.organization_id == org, _folded(Project.name, dialect).like(like))
            .order_by(Project.name.asc())
            .limit(limit)
        )
    ).scalars()
    people_rows = (
        await session.execute(
            select(User, Membership.department)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.organization_id == org,
                Membership.is_active.is_(True),
                or_(
                    _folded(User.full_name, dialect).like(like),
                    func.lower(User.email).like(f"%{term.lower()}%"),
                    _folded(func.coalesce(Membership.department, ""), dialect).like(like),
                ),
            )
            .order_by(User.full_name.asc())
            .limit(limit)
        )
    ).all()

    return SearchResponse(
        tasks=[
            SearchHit(
                id=t.id,
                title=t.title,
                subtitle=" · ".join(x for x in (project_name, owner) if x) or None,
                status=t.status,
            )
            for t, project_name, owner in task_rows
        ],
        projects=[SearchHit(id=p.id, title=p.name, subtitle=p.description, color=p.color) for p in project_rows],
        people=[
            SearchHit(id=u.id, title=u.full_name, subtitle=department or u.email, avatar_url=u.avatar_url)
            for u, department in people_rows
        ],
    )
