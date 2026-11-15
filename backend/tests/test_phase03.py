from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invitation import Invitation


async def _register_user(
    client: AsyncClient,
    email: str,
    org_name: str,
    full_name: str = "User Test",
) -> dict:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": "StrongPassword123!",
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.mark.asyncio
async def test_kanban_move_and_optimistic_version_conflict(client: AsyncClient) -> None:
    tokens = await _register_user(client, "kanban@pulse.dev", "Kanban Org")
    headers = _auth_headers(tokens)

    t1 = (
        await client.post(
            "/api/v1/tasks",
            json={"title": "Task A", "status": "TODO", "priority": "HIGH"},
            headers=headers,
        )
    ).json()
    t2 = (
        await client.post(
            "/api/v1/tasks",
            json={"title": "Task B", "status": "TODO", "priority": "MEDIUM"},
            headers=headers,
        )
    ).json()
    assert t1["version"] == 1
    assert t2["position"] > t1["position"]

    # Move Task A to IN_PROGRESS at position 0
    moved = await client.post(
        f"/api/v1/tasks/{t1['id']}/move",
        json={"status": "IN_PROGRESS", "position": 0, "expected_version": 1},
        headers=headers,
    )
    assert moved.status_code == 200, moved.text
    moved_data = moved.json()
    assert moved_data["status"] == "IN_PROGRESS"
    assert moved_data["version"] == 2

    # Stale version must return 409 VERSION_CONFLICT
    stale = await client.post(
        f"/api/v1/tasks/{t1['id']}/move",
        json={"status": "IN_REVIEW", "position": 0, "expected_version": 1},
        headers=headers,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"


@pytest.mark.asyncio
async def test_checklists_crud_and_reorder(client: AsyncClient) -> None:
    tokens = await _register_user(client, "checklist@pulse.dev", "Checklist Org")
    headers = _auth_headers(tokens)

    task = (
        await client.post(
            "/api/v1/tasks",
            json={"title": "Checklist Task"},
            headers=headers,
        )
    ).json()
    tid = task["id"]

    i1 = (
        await client.post(f"/api/v1/tasks/{tid}/checklist", json={"title": "Step 1"}, headers=headers)
    ).json()
    i2 = (
        await client.post(f"/api/v1/tasks/{tid}/checklist", json={"title": "Step 2"}, headers=headers)
    ).json()

    # Toggle i1 completed
    patch_res = await client.patch(
        f"/api/v1/tasks/{tid}/checklist/{i1['id']}",
        json={"is_completed": True, "title": "Step 1 Done"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["is_completed"] is True
    assert patch_res.json()["completed_at"] is not None

    # Reorder [i2, i1]
    reorder_res = await client.put(
        f"/api/v1/tasks/{tid}/checklist/reorder",
        json={"item_ids": [i2["id"], i1["id"]]},
        headers=headers,
    )
    assert reorder_res.status_code == 200
    reordered = reorder_res.json()
    assert [item["id"] for item in reordered] == [i2["id"], i1["id"]]

    # Verify task counters
    task_refreshed = (await client.get(f"/api/v1/tasks/{tid}", headers=headers)).json()
    assert task_refreshed["checklist_total"] == 2
    assert task_refreshed["checklist_completed"] == 1

    # Delete i2
    del_res = await client.delete(f"/api/v1/tasks/{tid}/checklist/{i2['id']}", headers=headers)
    assert del_res.status_code == 204


@pytest.mark.asyncio
async def test_dependencies_cycle_blocking_and_admin_override(client: AsyncClient) -> None:
    tokens = await _register_user(client, "deps@pulse.dev", "Deps Org", full_name="Owner User")
    headers = _auth_headers(tokens)

    a = (await client.post("/api/v1/tasks", json={"title": "Task A"}, headers=headers)).json()
    b = (await client.post("/api/v1/tasks", json={"title": "Task B"}, headers=headers)).json()
    c = (await client.post("/api/v1/tasks", json={"title": "Task C"}, headers=headers)).json()

    # Self-dependency rejected
    self_dep = await client.post(
        f"/api/v1/tasks/{a['id']}/dependencies",
        json={"depends_on_task_id": a["id"]},
        headers=headers,
    )
    assert self_dep.status_code == 422

    # B depends on A; C depends on B
    assert (
        await client.post(
            f"/api/v1/tasks/{b['id']}/dependencies",
            json={"depends_on_task_id": a["id"]},
            headers=headers,
        )
    ).status_code == 201
    assert (
        await client.post(
            f"/api/v1/tasks/{c['id']}/dependencies",
            json={"depends_on_task_id": b["id"]},
            headers=headers,
        )
    ).status_code == 201

    # Cycle A depends on C must be rejected
    cycle_res = await client.post(
        f"/api/v1/tasks/{a['id']}/dependencies",
        json={"depends_on_task_id": c["id"]},
        headers=headers,
    )
    assert cycle_res.status_code == 409
    assert cycle_res.json()["code"] == "DEPENDENCY_CYCLE_DETECTED"

    # Moving B to DONE without override must fail
    block_res = await client.post(
        f"/api/v1/tasks/{b['id']}/move",
        json={"status": "DONE", "position": 0},
        headers=headers,
    )
    assert block_res.status_code == 409
    assert block_res.json()["code"] == "DEPENDENCY_BLOCKED"

    # OWNER override succeeds and records audit
    override_res = await client.post(
        f"/api/v1/tasks/{b['id']}/move",
        json={"status": "DONE", "position": 0, "override_blocked": True},
        headers=headers,
    )
    assert override_res.status_code == 200
    assert override_res.json()["status"] == "DONE"

    activities = (
        await client.get(f"/api/v1/tasks/{b['id']}/activities", headers=headers)
    ).json()
    assert any(act["action"] == "DEPENDENCY_BLOCK_OVERRIDDEN" for act in activities)


@pytest.mark.asyncio
async def test_labels_crud_duplicate_and_task_filter(client: AsyncClient) -> None:
    tokens = await _register_user(client, "labels@pulse.dev", "Labels Org")
    headers = _auth_headers(tokens)

    lbl_res = await client.post(
        "/api/v1/labels",
        json={"name": "Urgente", "color": "#EF4444", "description": "Alta prioridade"},
        headers=headers,
    )
    assert lbl_res.status_code == 201
    lbl = lbl_res.json()

    # Duplicate name (case-insensitive) rejected
    dup_res = await client.post(
        "/api/v1/labels",
        json={"name": "urgente", "color": "#F59E0B"},
        headers=headers,
    )
    assert dup_res.status_code == 409

    t1 = (await client.post("/api/v1/tasks", json={"title": "Labeled"}, headers=headers)).json()
    t2 = (await client.post("/api/v1/tasks", json={"title": "Unlabeled"}, headers=headers)).json()

    assign_res = await client.post(
        f"/api/v1/tasks/{t1['id']}/labels/{lbl['id']}",
        headers=headers,
    )
    assert assign_res.status_code == 204

    filtered = (
        await client.get(f"/api/v1/tasks?label_id={lbl['id']}", headers=headers)
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == t1["id"]
    assert filtered["items"][0]["labels"][0]["name"] == "Urgente"
    assert t2["id"] != filtered["items"][0]["id"]


@pytest.mark.asyncio
async def test_teams_invitations_rbac_and_comments(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner_tokens = await _register_user(client, "owner@pulse.dev", "Team Org", full_name="Owner")
    owner_headers = _auth_headers(owner_tokens)

    # Create a team
    team_res = await client.post(
        "/api/v1/teams",
        json={"name": "Engenharia", "description": "Time core"},
        headers=owner_headers,
    )
    assert team_res.status_code == 201
    team = team_res.json()

    # Invite a MEMBER and a VIEWER
    inv_member = (
        await client.post(
            "/api/v1/invitations",
            json={"email": "member@pulse.dev", "role": "MEMBER", "team_id": team["id"]},
            headers=owner_headers,
        )
    ).json()
    assert inv_member["invite_token"]

    inv_viewer = (
        await client.post(
            "/api/v1/invitations",
            json={"email": "viewer@pulse.dev", "role": "VIEWER"},
            headers=owner_headers,
        )
    ).json()

    # Public info lookup works
    info_res = await client.get(f"/api/v1/invitations/info?token={inv_member['invite_token']}")
    assert info_res.status_code == 200
    assert info_res.json()["organization_name"] == "Team Org"

    # Member accepts invitation
    accept_member = await client.post(
        "/api/v1/invitations/accept",
        json={
            "token": inv_member["invite_token"],
            "full_name": "Member User",
            "password": "StrongPassword123!",
        },
    )
    assert accept_member.status_code == 200
    member_tokens = accept_member.json()
    member_headers = _auth_headers(member_tokens)

    # Single-use replay fails
    replay = await client.post(
        "/api/v1/invitations/accept",
        json={
            "token": inv_member["invite_token"],
            "full_name": "Replay",
            "password": "StrongPassword123!",
        },
    )
    assert replay.status_code == 409

    # Add member to team explicitly and verify
    add_tm = await client.post(
        f"/api/v1/teams/{team['id']}/members",
        json={"user_id": member_tokens["user"]["id"], "role": "MEMBER"},
        headers=owner_headers,
    )
    assert add_tm.status_code == 200
    assert len(add_tm.json()["members"]) == 1

    # Viewer accepts invitation
    accept_viewer = await client.post(
        "/api/v1/invitations/accept",
        json={
            "token": inv_viewer["invite_token"],
            "full_name": "Viewer User",
            "password": "StrongPassword123!",
        },
    )
    assert accept_viewer.status_code == 200
    viewer_headers = _auth_headers(accept_viewer.json())

    # RBAC: VIEWER cannot create task (403)
    viewer_task = await client.post(
        "/api/v1/tasks",
        json={"title": "Forbidden"},
        headers=viewer_headers,
    )
    assert viewer_task.status_code == 403

    # RBAC: MEMBER cannot create team, invitation, or project (403)
    assert (
        await client.post("/api/v1/teams", json={"name": "Nope"}, headers=member_headers)
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/invitations",
            json={"email": "x@pulse.dev", "role": "MEMBER"},
            headers=member_headers,
        )
    ).status_code == 403
    assert (
        await client.post("/api/v1/projects", json={"name": "Nope"}, headers=member_headers)
    ).status_code == 403

    # Comments: Owner creates comment; Member cannot edit/delete Owner's comment
    task = (
        await client.post("/api/v1/tasks", json={"title": "Comment Task"}, headers=owner_headers)
    ).json()
    comment = (
        await client.post(
            f"/api/v1/tasks/{task['id']}/comments",
            json={"content": "Owner note"},
            headers=owner_headers,
        )
    ).json()
    assert (
        await client.patch(
            f"/api/v1/tasks/{task['id']}/comments/{comment['id']}",
            json={"content": "Hacked"},
            headers=member_headers,
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/tasks/{task['id']}/comments/{comment['id']}",
            headers=member_headers,
        )
    ).status_code == 403

    # Revoked & expired invitation checks
    inv_revoked = (
        await client.post(
            "/api/v1/invitations",
            json={"email": "revoked@pulse.dev", "role": "MEMBER"},
            headers=owner_headers,
        )
    ).json()
    del_inv = await client.delete(
        f"/api/v1/invitations/{inv_revoked['id']}", headers=owner_headers
    )
    assert del_inv.status_code == 204
    revoked_info = await client.get(f"/api/v1/invitations/info?token={inv_revoked['invite_token']}")
    assert revoked_info.status_code == 200
    assert revoked_info.json()["status"] == "REVOKED"
    assert (
        await client.post(
            "/api/v1/invitations/accept",
            json={
                "token": inv_revoked["invite_token"],
                "full_name": "Revoked",
                "password": "StrongPassword123!",
            },
        )
    ).status_code == 409

    inv_expired = (
        await client.post(
            "/api/v1/invitations",
            json={"email": "expired@pulse.dev", "role": "MEMBER"},
            headers=owner_headers,
        )
    ).json()
    await db_session.execute(
        update(Invitation)
        .where(Invitation.id == UUID(inv_expired["id"]))
        .values(expires_at=datetime.now(UTC) - timedelta(hours=1))
    )
    await db_session.flush()
    expired_info = await client.get(f"/api/v1/invitations/info?token={inv_expired['invite_token']}")
    assert expired_info.status_code == 200
    assert expired_info.json()["status"] == "EXPIRED"
    assert (
        await client.post(
            "/api/v1/invitations/accept",
            json={
                "token": inv_expired["invite_token"],
                "full_name": "Expired",
                "password": "StrongPassword123!",
            },
        )
    ).status_code == 409


@pytest.mark.asyncio
async def test_project_indicators_and_multi_tenant_isolation(client: AsyncClient) -> None:
    org_a = await _register_user(client, "orga@pulse.dev", "Org A")
    org_b = await _register_user(client, "orgb@pulse.dev", "Org B")
    h_a = _auth_headers(org_a)
    h_b = _auth_headers(org_b)

    proj = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Alpha", "color": "#6366F1"},
            headers=h_a,
        )
    ).json()

    past_due = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    await client.post(
        "/api/v1/tasks",
        json={"title": "Done task", "project_id": proj["id"], "status": "DONE"},
        headers=h_a,
    )
    await client.post(
        "/api/v1/tasks",
        json={"title": "Overdue task", "project_id": proj["id"], "due_at": past_due},
        headers=h_a,
    )

    proj_detail = (await client.get(f"/api/v1/projects/{proj['id']}", headers=h_a)).json()
    ind = proj_detail["indicators"]
    assert ind["total_tasks"] == 2
    assert ind["completed_tasks"] == 1
    assert ind["open_tasks"] == 1
    assert ind["overdue_tasks"] == 1
    assert ind["progress_percent"] == 50

    # Org B cannot access Org A project
    assert (await client.get(f"/api/v1/projects/{proj['id']}", headers=h_b)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/projects/{proj['id']}",
            json={"name": "Hijack"},
            headers=h_b,
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/tasks/{uuid4()}", headers=h_b)
    ).status_code == 404
