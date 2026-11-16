"""Manager approval: member completes -> IN_REVIEW pending; manager approves or sends back."""

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from tests.test_whatsapp import _h, _register


async def _member(client: AsyncClient, owner_h: dict, email: str) -> dict:
    inv = (await client.post("/api/v1/invitations", json={"email": email, "role": "MEMBER"}, headers=owner_h)).json()
    res = await client.post(
        "/api/v1/invitations/accept",
        json={"token": inv["invite_token"], "full_name": "Bruno Membro", "password": "StrongPassword123!"},
    )
    assert res.status_code == 200, res.text
    client.cookies.clear()
    return res.json()


async def _notes(session: AsyncSession, user_id: str, kind: str) -> list[Notification]:
    rows = await session.scalars(
        select(Notification).where(Notification.user_id == UUID(user_id), Notification.type == kind)
    )
    return list(rows)


@pytest.mark.asyncio
async def test_member_completion_waits_for_manager(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await _register(client, "gestor.aprova@pulse.dev", "Org Aprova")
    oh = _h(owner)
    member = await _member(client, oh, "bruno.aprova@pulse.dev")
    mh = _h(member)
    task = (
        await client.post(
            "/api/v1/tasks",
            json={"title": "Pagar fornecedor X", "requires_approval": True, "assignee_id": member["user"]["id"]},
            headers=oh,
        )
    ).json()
    assert task["requires_approval"] is True and task["approval_status"] is None

    # Members cannot remove the rule
    assert (await client.patch(f"/api/v1/tasks/{task['id']}", json={"requires_approval": False}, headers=mh)).status_code == 403

    # Member completes -> goes to review, managers are notified
    done = (await client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "DONE"}, headers=mh)).json()
    assert done["status"] == "IN_REVIEW" and done["approval_status"] == "PENDING" and done["completed_at"] is None
    assert done["approval_requested_by"] == member["user"]["id"]
    assert len(await _notes(db_session, owner["user"]["id"], "APPROVAL_REQUESTED")) == 1
    # Completing again does not notify twice
    again = (await client.post(f"/api/v1/tasks/{task['id']}/move", json={"status": "DONE", "position": 0}, headers=mh)).json()
    assert again["status"] == "IN_REVIEW"
    assert len(await _notes(db_session, owner["user"]["id"], "APPROVAL_REQUESTED")) == 1

    pending = (await client.get("/api/v1/approvals/pending", headers=oh)).json()
    assert [t["id"] for t in pending] == [task["id"]]
    assert (await client.get("/api/v1/approvals/pending", headers=mh)).status_code == 403

    # Send back with a note -> in progress, comment, requester notified
    back = (await client.post(f"/api/v1/approvals/{task['id']}", json={"approve": False, "note": "Falta o comprovante"}, headers=oh)).json()
    assert back["status"] == "IN_PROGRESS" and back["approval_status"] == "REJECTED" and back["approval_note"] == "Falta o comprovante"
    comments = (await client.get(f"/api/v1/tasks/{task['id']}/comments", headers=oh)).json()
    assert any("Falta o comprovante" in c["content"] for c in comments)
    assert len(await _notes(db_session, member["user"]["id"], "APPROVAL_REJECTED")) == 1
    assert (await client.post(f"/api/v1/approvals/{task['id']}", json={"approve": True}, headers=oh)).status_code == 409

    # Asks again (Kanban), manager approves -> done
    moved = (await client.post(f"/api/v1/tasks/{task['id']}/move", json={"status": "DONE", "position": 0}, headers=mh)).json()
    assert moved["status"] == "IN_REVIEW" and moved["approval_status"] == "PENDING"
    ok = (await client.post(f"/api/v1/approvals/{task['id']}", json={"approve": True}, headers=oh)).json()
    assert ok["status"] == "DONE" and ok["approval_status"] == "APPROVED" and ok["approval_decided_by"] == owner["user"]["id"]
    assert len(await _notes(db_session, member["user"]["id"], "APPROVAL_APPROVED")) == 1
    assert (await client.get("/api/v1/approvals/pending", headers=oh)).json() == []

    audit = (await client.get(f"/api/v1/audit?entity_id={task['id']}", headers=oh)).json()["items"]
    assert {"APPROVAL_REQUESTED", "APPROVAL_REJECTED", "APPROVAL_APPROVED"} <= {i["action"] for i in audit}

    # Tasks without the rule and managers completing directly are unaffected
    plain = (await client.post("/api/v1/tasks", json={"title": "Sem aprovação"}, headers=oh)).json()
    assert (await client.patch(f"/api/v1/tasks/{plain['id']}", json={"status": "DONE"}, headers=mh)).json()["status"] == "DONE"
    direct = (await client.post("/api/v1/tasks", json={"title": "Gestor conclui", "requires_approval": True}, headers=oh)).json()
    d = (await client.patch(f"/api/v1/tasks/{direct['id']}", json={"status": "DONE"}, headers=oh)).json()
    assert d["status"] == "DONE" and d["approval_status"] == "APPROVED"

    # Other workspace cannot approve
    other = await _register(client, "outro.aprova@pulse.dev", "Outra Aprova")
    t2 = (await client.post("/api/v1/tasks", json={"title": "Outra", "requires_approval": True}, headers=oh)).json()
    await client.patch(f"/api/v1/tasks/{t2['id']}", json={"status": "DONE"}, headers=mh)
    assert (await client.post(f"/api/v1/approvals/{t2['id']}", json={"approve": True}, headers=_h(other))).status_code == 404


@pytest.mark.asyncio
async def test_payment_template_requires_approval(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await _register(client, "tpl.aprova@pulse.dev", "Org Tpl Aprova")
    r = await client.post("/api/v1/project-templates/instantiate-task", json={"template_id": "builtin:tarefa-pagamento"}, headers=_h(owner))
    task = (await client.get(f"/api/v1/tasks/{r.json()['task_id']}", headers=_h(owner))).json()
    assert task["requires_approval"] is True
