from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient


async def _register_user(
    client: AsyncClient,
    email: str,
    full_name: str,
    org_name: str,
) -> dict:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": "StrongPassword123!",
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_tasks_projects_and_dashboard_summary(client: AsyncClient) -> None:
    auth = await _register_user(client, "ops@pulse.dev", "Ana Silva", "Operações Alpha")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    user_id = auth["user"]["id"]

    # List org members
    members_res = await client.get("/api/v1/organizations/members", headers=headers)
    assert members_res.status_code == 200
    assert len(members_res.json()) == 1
    assert members_res.json()[0]["user_id"] == user_id

    # Create project
    proj_res = await client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Lançamento Q4", "description": "Operação crítica", "color": "#4F46E5"},
    )
    assert proj_res.status_code == 201
    project_id = proj_res.json()["id"]

    now = datetime.now(UTC)

    # 1. Overdue + IN_PROGRESS task
    overdue_res = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Revisar contrato",
            "project_id": project_id,
            "status": "IN_PROGRESS",
            "priority": "URGENT",
            "due_at": (now - timedelta(hours=3)).isoformat(),
            "assignee_id": user_id,
        },
    )
    assert overdue_res.status_code == 201
    overdue_task = overdue_res.json()
    assert overdue_task["status"] == "IN_PROGRESS"
    assert overdue_task["deadline_state"] == "OVERDUE"

    # 2. Due TODAY without project
    today_res = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Confirmar entrega",
            "status": "TODO",
            "priority": "HIGH",
            "due_at": (now + timedelta(minutes=30)).isoformat(),
        },
    )
    assert today_res.status_code == 201
    assert today_res.json()["deadline_state"] == "TODAY"

    # 3. Dashboard summary reflects real counts
    dash_res = await client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["counts"]["overdue"] == 1
    assert dash["counts"]["today"] == 1
    assert dash["counts"]["total_open"] == 2
    assert len(dash["overdue_tasks"]) == 1
    assert len(dash["today_tasks"]) == 1
    assert len(dash["projects_summary"]) == 1
    assert len(dash["recent_activities"]) >= 3

    # 4. Complete task via PATCH
    patch_res = await client.patch(
        f"/api/v1/tasks/{overdue_task['id']}",
        headers=headers,
        json={"status": "DONE"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "DONE"
    assert patch_res.json()["deadline_state"] == "COMPLETED"
    assert patch_res.json()["completed_at"] is not None


@pytest.mark.asyncio
async def test_multi_tenant_isolation(client: AsyncClient) -> None:
    org_a = await _register_user(client, "a@pulse.dev", "User A", "Org A")
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}

    proj_a = await client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={"name": "Segredo Org A"},
    )
    assert proj_a.status_code == 201
    proj_a_id = proj_a.json()["id"]

    task_a = await client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "Tarefa privada Org A", "project_id": proj_a_id},
    )
    assert task_a.status_code == 201
    task_a_id = task_a.json()["id"]

    # Register Org B
    org_b = await _register_user(client, "b@pulse.dev", "User B", "Org B")
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

    # Org B cannot see Org A's tasks or projects
    list_b = await client.get("/api/v1/tasks", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0

    get_task_b = await client.get(f"/api/v1/tasks/{task_a_id}", headers=headers_b)
    assert get_task_b.status_code == 404

    patch_task_b = await client.patch(
        f"/api/v1/tasks/{task_a_id}",
        headers=headers_b,
        json={"title": "Tentativa invasão"},
    )
    assert patch_task_b.status_code == 404

    get_proj_b = await client.get(f"/api/v1/projects/{proj_a_id}", headers=headers_b)
    assert get_proj_b.status_code == 404

    # Org B cannot create a task linked to Org A's project
    cross_create = await client.post(
        "/api/v1/tasks",
        headers=headers_b,
        json={"title": "Cross tenant", "project_id": proj_a_id},
    )
    assert cross_create.status_code == 404

