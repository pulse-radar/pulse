from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth, require_roles
from app.core.config import get_settings
from app.core.database import get_db_session
from app.domain.enums import MembershipRole
from app.integrations.storage.base import StorageProvider
from app.integrations.storage.local import get_storage_provider
from app.schemas.imports import (
    ImportAnalyzeRequest,
    ImportBulkUpdate,
    ImportCapabilitiesResponse,
    ImportConfirmRequest,
    ImportConfirmResponse,
    ImportItemsResponse,
    ImportItemUpdate,
    ImportJobListResponse,
    ImportJobResponse,
    ImportTextRequest,
)
from app.services.imports.errors import ImportError_
from app.services.imports.service import ImportService

router = APIRouter(prefix="/imports", tags=["imports"])

WRITE_ROLES = (MembershipRole.OWNER, MembershipRole.ADMIN, MembershipRole.MEMBER)


async def _committed(session: AsyncSession, result, background: BackgroundTasks | None = None):
    """Commit BEFORE responding: the client polls/refetches immediately after a write,
    and the session dependency only commits during teardown (after the response)."""
    await session.commit()
    if background is not None and get_settings().import_inline_processing:
        from app.workers.tick import kick_imports

        # Runs after the response is sent; never inside the request/response cycle.
        background.add_task(kick_imports)
    return result


def get_import_storage() -> StorageProvider:
    return get_storage_provider()


def _service(auth: AuthContext, session: AsyncSession, storage: StorageProvider) -> ImportService:
    tz = auth.user.timezone or auth.organization.default_timezone or "UTC"
    return ImportService(
        session,
        organization_id=auth.organization.id,
        user_id=auth.user.id,
        role=auth.role,
        timezone_name=tz,
        storage=storage,
    )


@router.get("/capabilities", response_model=ImportCapabilitiesResponse)
async def capabilities(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportCapabilitiesResponse:
    return _service(auth, session, storage).capabilities()


@router.get("", response_model=ImportJobListResponse)
async def list_imports(
    limit: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportJobListResponse:
    return ImportJobListResponse(items=await _service(auth, session, storage).list_jobs(limit))


@router.post("", response_model=ImportJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_import(
    request: Request,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    default_project_id: UUID | None = Form(default=None),
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportJobResponse:
    settings = get_settings()
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.import_max_file_bytes + 64 * 1024:
        raise ImportError_(
            "FILE_TOO_LARGE", "O arquivo excede o tamanho máximo permitido.", status_code=413
        )
    # Read at most limit+1 bytes: never buffer an unbounded upload in memory.
    content = await file.read(settings.import_max_file_bytes + 1)
    await file.close()
    result = await _service(auth, session, storage).create_from_upload(
        file.filename, content, default_project_id
    )
    return await _committed(session, result, background)


@router.post("/text", response_model=ImportJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def import_text(
    payload: ImportTextRequest,
    background: BackgroundTasks,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportJobResponse:
    result = await _service(auth, session, storage).create_from_text(payload)
    return await _committed(session, result, background)


@router.get("/{job_id}", response_model=ImportJobResponse)
async def get_import(
    job_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportJobResponse:
    return await _service(auth, session, storage).get(job_id)


@router.post(
    "/{job_id}/analyze", response_model=ImportJobResponse, status_code=status.HTTP_202_ACCEPTED
)
async def analyze_import(
    job_id: UUID,
    payload: ImportAnalyzeRequest,
    background: BackgroundTasks,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportJobResponse:
    result = await _service(auth, session, storage).analyze(job_id, payload)
    return await _committed(session, result, background)


@router.get("/{job_id}/items", response_model=ImportItemsResponse)
async def list_import_items(
    job_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportItemsResponse:
    return await _service(auth, session, storage).list_items(job_id)


@router.patch("/{job_id}/items/{item_id}", response_model=ImportItemsResponse)
async def update_import_item(
    job_id: UUID,
    item_id: UUID,
    payload: ImportItemUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportItemsResponse:
    result = await _service(auth, session, storage).update_item(job_id, item_id, payload)
    return await _committed(session, result)


@router.post("/{job_id}/items/bulk", response_model=ImportItemsResponse)
async def bulk_update_import_items(
    job_id: UUID,
    payload: ImportBulkUpdate,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportItemsResponse:
    result = await _service(auth, session, storage).bulk_update(job_id, payload)
    return await _committed(session, result)


@router.post("/{job_id}/confirm", response_model=ImportConfirmResponse)
async def confirm_import(
    job_id: UUID,
    payload: ImportConfirmRequest,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportConfirmResponse:
    result = await _service(auth, session, storage).confirm(job_id, payload.idempotency_key)
    return await _committed(session, result)


@router.post("/{job_id}/cancel", response_model=ImportJobResponse)
async def cancel_import(
    job_id: UUID,
    auth: AuthContext = Depends(require_roles(*WRITE_ROLES)),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_import_storage),
) -> ImportJobResponse:
    result = await _service(auth, session, storage).cancel(job_id)
    return await _committed(session, result)
