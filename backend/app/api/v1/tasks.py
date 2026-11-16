from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.database import get_db_session
from app.domain.enums import MembershipRole, TaskPriority, TaskStatus
from app.schemas.task import (
    ChecklistItemCreate,
    ChecklistItemResponse,
    ChecklistItemUpdate,
    ChecklistReorderRequest,
    TaskActivityResponse,
    TaskCommentCreate,
    TaskCommentResponse,
    TaskCommentUpdate,
    TaskCreate,
    TaskDependenciesResponse,
    TaskDependencyCreate,
    TaskListResponse,
    TaskMoveRequest,
    TaskParticipantsUpdate,
    TaskResponse,
    TaskUpdate,
)
from app.services.label import LabelService
from app.services.task import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])

WRITE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN, MembershipRole.MEMBER)


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    team_id: UUID | None = Query(default=None),
    label_id: UUID | None = Query(default=None),
    assignee_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    assigned_to_me: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> TaskListResponse:
    effective_assignee = auth.user.id if assigned_to_me else assignee_id
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_tasks(
        status=status_filter,
        priority=priority,
        project_id=project_id,
        team_id=team_id,
        label_id=label_id,
        search=search,
        assigned_user_id=effective_assignee,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).create_task(
        payload=payload,
        actor_id=auth.user.id,
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).get_task(task_id)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).update_task(
        task_id=task_id,
        payload=payload,
        actor_id=auth.user.id,
        actor_role=auth.role,
    )


@router.post("/{task_id}/move", response_model=TaskResponse)
async def move_task(
    task_id: UUID,
    payload: TaskMoveRequest,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).move_task(
        task_id=task_id,
        payload=payload,
        actor_id=auth.user.id,
        actor_role=auth.role,
    )


@router.put("/{task_id}/participants", response_model=TaskResponse)
async def set_task_participants(
    task_id: UUID,
    payload: TaskParticipantsUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).set_participants(
        task_id=task_id,
        participant_ids=payload.participant_ids,
        actor_id=auth.user.id,
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).delete_task(
        task_id=task_id,
        actor_id=auth.user.id,
        actor_role=auth.role,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Labels on Task ---


@router.post("/{task_id}/labels/{label_id}", status_code=status.HTTP_204_NO_CONTENT)
async def assign_label_to_task(
    task_id: UUID,
    label_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await LabelService(session, auth.organization.id).assign_to_task(
        task_id=task_id,
        label_id=label_id,
        actor_id=auth.user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{task_id}/labels/{label_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_label_from_task(
    task_id: UUID,
    label_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await LabelService(session, auth.organization.id).remove_from_task(
        task_id=task_id,
        label_id=label_id,
        actor_id=auth.user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Checklists ---


@router.get("/{task_id}/checklist", response_model=list[ChecklistItemResponse])
async def list_checklist(
    task_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[ChecklistItemResponse]:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_checklist(task_id)


@router.post(
    "/{task_id}/checklist",
    response_model=ChecklistItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_checklist_item(
    task_id: UUID,
    payload: ChecklistItemCreate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> ChecklistItemResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).add_checklist_item(
        task_id=task_id,
        payload=payload,
        actor_id=auth.user.id,
    )


@router.put("/{task_id}/checklist/reorder", response_model=list[ChecklistItemResponse])
async def reorder_checklist(
    task_id: UUID,
    payload: ChecklistReorderRequest,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> list[ChecklistItemResponse]:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).reorder_checklist(
        task_id=task_id,
        item_ids=payload.item_ids,
    )


@router.patch("/{task_id}/checklist/{item_id}", response_model=ChecklistItemResponse)
async def update_checklist_item(
    task_id: UUID,
    item_id: UUID,
    payload: ChecklistItemUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> ChecklistItemResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).update_checklist_item(
        task_id=task_id,
        item_id=item_id,
        payload=payload,
        actor_id=auth.user.id,
    )


@router.delete("/{task_id}/checklist/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_checklist_item(
    task_id: UUID,
    item_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).delete_checklist_item(
        task_id=task_id,
        item_id=item_id,
        actor_id=auth.user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Dependencies ---


@router.get("/{task_id}/dependencies", response_model=TaskDependenciesResponse)
async def list_dependencies(
    task_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> TaskDependenciesResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_dependencies(task_id)


@router.post(
    "/{task_id}/dependencies",
    response_model=TaskDependenciesResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_dependency(
    task_id: UUID,
    payload: TaskDependencyCreate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskDependenciesResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).add_dependency(
        task_id=task_id,
        depends_on_task_id=payload.depends_on_task_id,
        actor_id=auth.user.id,
    )


@router.delete("/{task_id}/dependencies/{dependency_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_dependency(
    task_id: UUID,
    dependency_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).remove_dependency(
        task_id=task_id,
        dependency_id=dependency_id,
        actor_id=auth.user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Comments ---


@router.get("/{task_id}/comments", response_model=list[TaskCommentResponse])
async def list_comments(
    task_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[TaskCommentResponse]:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_comments(task_id)


@router.post(
    "/{task_id}/comments",
    response_model=TaskCommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_comment(
    task_id: UUID,
    payload: TaskCommentCreate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskCommentResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).add_comment(
        task_id=task_id,
        payload=payload,
        actor_id=auth.user.id,
    )


@router.patch("/{task_id}/comments/{comment_id}", response_model=TaskCommentResponse)
async def update_comment(
    task_id: UUID,
    comment_id: UUID,
    payload: TaskCommentUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> TaskCommentResponse:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).update_comment(
        task_id=task_id,
        comment_id=comment_id,
        payload=payload,
        actor_id=auth.user.id,
    )


@router.delete("/{task_id}/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    task_id: UUID,
    comment_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).delete_comment(
        task_id=task_id,
        comment_id=comment_id,
        actor_id=auth.user.id,
        actor_role=auth.role,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Activities ---


@router.get("/{task_id}/activities", response_model=list[TaskActivityResponse])
async def list_activities(
    task_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[TaskActivityResponse]:
    return await TaskService(session, auth.organization.id, timezone_name=auth.user.timezone).list_activities(task_id)

