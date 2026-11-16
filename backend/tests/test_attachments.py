"""Attachments: validation by content, tenant isolation, permissions, idempotency, audit."""

import io
import zipfile
from uuid import UUID

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import attachments as api
from app.integrations.storage.base import StorageError
from app.models.audit import ActivityLog
from app.models.organization import Membership
from app.services.attachment_validation import validate_attachment
from tests.test_member_profile import MemoryStorage
from tests.test_whatsapp import _h, _register

MB = 1024 * 1024


@pytest.fixture
def storage(monkeypatch) -> MemoryStorage:
    mem = MemoryStorage()
    monkeypatch.setattr(api, "get_storage_provider", lambda: mem)
    return mem


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (99, 102, 241)).save(buf, format="PNG")
    return buf.getvalue()


def docx(with_macro: bool = False) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
        if with_macro:
            z.writestr("word/vbaProject.bin", b"macro")
    return buf.getvalue()


PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def test_validation_by_content() -> None:
    assert validate_attachment("foto.png", png(), 10 * MB).is_image
    assert validate_attachment("Relatório final.PDF", PDF, 10 * MB).mime == "application/pdf"
    assert validate_attachment("contrato.docx", docx(), 10 * MB).extension == ".docx"
    assert validate_attachment("lista.csv", "nome;valor\nAna;10\n".encode(), 10 * MB).mime == "text/csv"
    bad = [
        ("virus.exe", b"MZ\x90\x00binary", "UNSUPPORTED_FORMAT"),
        ("foto.png", PDF, "FILE_TYPE_MISMATCH"),  # PDF renamed to .png
        ("script.txt", b"<script>alert(1)</script>", "FILE_TYPE_MISMATCH"),
        ("macro.docx", docx(with_macro=True), "FILE_HAS_MACROS"),
        ("pagina.html", b"<html></html>", "UNSUPPORTED_FORMAT"),
        ("vazio.pdf", b"", "FILE_EMPTY"),
    ]
    for name, content, code in bad:
        with pytest.raises(Exception) as exc:
            validate_attachment(name, content, 10 * MB)
        assert getattr(exc.value, "code", None) == code, name
    with pytest.raises(Exception) as big:
        validate_attachment("grande.pdf", PDF + b"x" * (2 * MB), 1 * MB)
    assert big.value.code == "FILE_TOO_LARGE"


@pytest.mark.asyncio
async def test_task_attachment_lifecycle(client: AsyncClient, db_session: AsyncSession, storage: MemoryStorage) -> None:
    owner = await _register(client, "anexos@pulse.dev", "Org Anexos")
    h = _h(owner)
    task = (await client.post("/api/v1/tasks", json={"title": "Contrato"}, headers=h)).json()

    up = await client.post(f"/api/v1/tasks/{task['id']}/attachments", files={"file": ("../../etc/foto.png", png(), "application/octet-stream")}, headers=h)
    assert up.status_code == 201, up.text
    att = up.json()
    assert att["file_name"] == "foto.png" and att["content_type"] == "image/png" and att["is_image"] and att["can_delete"]
    key = next(iter(storage.files))
    assert key.startswith(f"attachments/{owner['organization']['id']}/") and key.endswith(".png") and "foto" not in key

    again = await client.post(f"/api/v1/tasks/{task['id']}/attachments", files={"file": ("foto.png", png(), "image/png")}, headers=h)
    assert again.json()["id"] == att["id"] and len(storage.files) == 1  # idempotent

    listed = (await client.get(f"/api/v1/tasks/{task['id']}/attachments", headers=h)).json()
    assert [a["id"] for a in listed] == [att["id"]]

    dl = await client.get(f"/api/v1/attachments/{att['id']}/download?inline=true", headers=h)
    assert dl.status_code == 200 and dl.content == png()
    assert dl.headers["content-disposition"].startswith("inline") and dl.headers["x-content-type-options"] == "nosniff"

    # Another workspace: cannot list, download, upload or delete
    stranger = await _register(client, "intruso.anexo@pulse.dev", "Org Intrusa")
    hs = _h(stranger)
    assert (await client.get(f"/api/v1/tasks/{task['id']}/attachments", headers=hs)).status_code == 404
    assert (await client.get(f"/api/v1/attachments/{att['id']}/download", headers=hs)).status_code == 404
    assert (await client.delete(f"/api/v1/attachments/{att['id']}", headers=hs)).status_code == 404
    assert (await client.post(f"/api/v1/tasks/{task['id']}/attachments", files={"file": ("x.pdf", PDF, "application/pdf")}, headers=hs)).status_code == 404

    # Invalid content and oversize are refused by the backend
    bad = await client.post(f"/api/v1/tasks/{task['id']}/attachments", files={"file": ("nota.pdf", b"MZ\x90 not a pdf", "application/pdf")}, headers=h)
    assert bad.status_code == 422 and bad.json()["code"] == "FILE_TYPE_MISMATCH"

    # Delete: soft (audit kept), bytes removed, gone from list/download
    gone = await client.delete(f"/api/v1/attachments/{att['id']}", headers=h)
    assert gone.status_code == 204 and storage.files == {}
    assert (await client.get(f"/api/v1/tasks/{task['id']}/attachments", headers=h)).json() == []
    assert (await client.get(f"/api/v1/attachments/{att['id']}/download", headers=h)).status_code == 404
    actions = set((await db_session.execute(select(ActivityLog.action))).scalars())
    assert {"ATTACHMENT_CREATED", "ATTACHMENT_DELETED"} <= actions


@pytest.mark.asyncio
async def test_permissions_project_comment_and_storage_failure(
    client: AsyncClient, db_session: AsyncSession, storage: MemoryStorage, monkeypatch
) -> None:
    owner = await _register(client, "perm.anexo@pulse.dev", "Org Perm")
    member = await _register(client, "membro.anexo@pulse.dev", "Pessoal Membro")
    org = UUID(owner["organization"]["id"])
    db_session.add(Membership(user_id=UUID(member["user"]["id"]), organization_id=org, role="MEMBER", is_active=True))
    await db_session.flush()
    h = _h(owner)
    task = (await client.post("/api/v1/tasks", json={"title": "Reforma"}, headers=h)).json()
    up = (await client.post(f"/api/v1/tasks/{task['id']}/attachments", files={"file": ("orcamento.pdf", PDF, "application/pdf")}, headers=h)).json()
    assert up["content_type"] == "application/pdf"

    # Project attachment
    project = (await client.post("/api/v1/projects", json={"name": "Obra"}, headers=h)).json()
    p_att = await client.post(f"/api/v1/projects/{project['id']}/attachments", files={"file": ("planta.docx", docx(), "x")}, headers=h)
    assert p_att.status_code == 201 and p_att.json()["project_id"] == project["id"]
    assert len((await client.get(f"/api/v1/projects/{project['id']}/attachments", headers=h)).json()) == 1

    # Comment attachment (comment must belong to the task)
    comment = (await client.post(f"/api/v1/tasks/{task['id']}/comments", json={"content": "Segue a foto"}, headers=h)).json()
    c_att = await client.post(f"/api/v1/tasks/{task['id']}/attachments", data={"comment_id": comment["id"]}, files={"file": ("obra.png", png(), "image/png")}, headers=h)
    assert c_att.status_code == 201 and c_att.json()["comment_id"] == comment["id"]

    # A plain member cannot delete someone else's file; a viewer cannot upload
    from app.core.exceptions import ForbiddenError
    from app.services.attachments import AttachmentService

    svc = AttachmentService(db_session, org, storage)
    member_id = UUID(member["user"]["id"])
    with pytest.raises(ForbiddenError):
        await svc.delete(UUID(up["id"]), member_id, "MEMBER")
    with pytest.raises(ForbiddenError):
        await svc.upload(filename="x.pdf", content=PDF, actor_id=member_id, actor_role="VIEWER", task_id=UUID(task["id"]))
    mine = await svc.upload(filename="meu.pdf", content=PDF + b"%m", actor_id=member_id, actor_role="MEMBER", task_id=UUID(task["id"]))
    assert mine.can_delete
    await svc.delete(mine.id, member_id, "MEMBER")  # own file: allowed

    # Storage outage -> clear 503, nothing half-saved
    class Broken(MemoryStorage):
        async def put_object(self, key, content, content_type):
            raise StorageError("down")

    monkeypatch.setattr(api, "get_storage_provider", lambda: Broken())
    fail = await client.post(f"/api/v1/tasks/{task['id']}/attachments", files={"file": ("novo.pdf", PDF + b"%novo", "application/pdf")}, headers=h)
    assert fail.status_code == 503 and fail.json()["code"] == "STORAGE_UNAVAILABLE"
