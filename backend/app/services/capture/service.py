"""Per-person capture settings: connect Google, choose sources, meeting webhook link."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import jwt
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.crypto import decrypt_secret, encrypt_secret, sha256_hex
from app.core.exceptions import ForbiddenError, NotFoundError, PulseError
from app.integrations.google import client as google
from app.integrations.google.client import GoogleApi, GoogleError
from app.models.capture import CaptureConnection, CaptureEvent
from app.models.project import Project
from app.services.capture import sync

STATE_TTL = timedelta(minutes=15)
_DRIVE_ID = re.compile(r"(?:folders/|/d/|id=)([\w-]{10,})")
SCHEDULE_MIMES = ("application/json", "text/csv", "text/plain", "application/vnd.google-apps.spreadsheet")


class CaptureEventOut(BaseModel):
    source: str
    title: str | None
    link: str | None
    status: str
    tasks_created: int
    task_id: UUID | None
    import_job_id: UUID | None
    created_at: datetime
    updated_at: datetime


class CaptureStatus(BaseModel):
    google_available: bool
    realtime_drive_calendar: bool
    realtime_gmail: bool
    connected: bool
    google_email: str | None = None
    google_status: str = "DISCONNECTED"
    google_error: str | None = None
    mode: Literal["AUTO", "REVIEW"] = "AUTO"
    default_project_id: UUID | None = None
    gmail_enabled: bool = False
    gmail_label: str = "PULSE"
    drive_enabled: bool = False
    drive_folder_id: str | None = None
    drive_folder_name: str | None = None
    meet_notes_enabled: bool = False
    calendar_enabled: bool = False
    calendar_id: str = "primary"
    calendar_keyword: str | None = None
    cronograma_enabled: bool = False
    cronograma_file_id: str | None = None
    cronograma_file_name: str | None = None
    cronograma_horizon_days: int = 0  # 0 = every future stage as soon as the schedule is published
    cronograma_owner: str | None = None  # someone else in the workspace already keeps it on
    meeting_webhook_active: bool = False
    meeting_webhook_created_at: datetime | None = None
    meeting_webhook_url: str | None = None  # only right after it is created
    last_sync_at: datetime | None = None
    recent: list[CaptureEventOut] = Field(default_factory=list)


class CaptureSettingsIn(BaseModel):
    mode: Literal["AUTO", "REVIEW"] | None = None
    default_project_id: UUID | None = None
    clear_default_project: bool = False
    gmail_enabled: bool | None = None
    gmail_label: str | None = Field(default=None, min_length=1, max_length=100)
    drive_enabled: bool | None = None
    drive_folder: str | None = Field(default=None, max_length=500)  # id or folder URL
    meet_notes_enabled: bool | None = None
    calendar_enabled: bool | None = None
    calendar_id: str | None = Field(default=None, min_length=1, max_length=255)
    calendar_keyword: str | None = Field(default=None, max_length=60)
    cronograma_enabled: bool | None = None
    cronograma_file: str | None = Field(default=None, max_length=500)  # id or Drive link
    cronograma_horizon_days: int | None = Field(default=None, ge=0, le=120)


API_NAMES = {"drive": "Google Drive API", "calendar": "Google Calendar API", "gmail": "Gmail API"}


def google_problem(exc: GoogleError, api: str, not_found: str) -> PulseError:
    """Explain WHY Google refused, instead of a generic "not found"."""
    reason = (exc.reason or "").lower()
    text = (exc.message or "").lower()
    if reason in ("accessnotconfigured", "service_disabled") or "has not been used in project" in text or "is disabled" in text:
        return PulseError(
            "GOOGLE_API_DISABLED",
            f"A {API_NAMES[api]} não está ativada no projeto do Google Cloud. Ative em APIs e serviços → Biblioteca, "
            "espere 2 minutos e tente de novo.",
        )
    if reason in ("insufficientpermissions", "access_token_scope_insufficient") or "insufficient" in text:
        return PulseError(
            "GOOGLE_SCOPE_MISSING",
            "O Google não deu permissão de leitura do Drive. Clique em Desconectar, conecte de novo e marque todas "
            "as caixas na tela de permissões.",
        )
    if exc.status in (401,):
        return PulseError("GOOGLE_RECONNECT", "Reconecte sua conta Google.")
    if exc.status == 404:
        return PulseError("DRIVE_NOT_FOUND", not_found)
    return PulseError("GOOGLE_API_ERROR", f"O Google recusou ({exc.status}): {exc.message[:200]}")


def parse_drive_folder(value: str) -> str:
    value = value.strip()
    m = _DRIVE_ID.search(value)
    return m.group(1) if m else value


def make_state(user_id: UUID, org_id: UUID, settings: Settings) -> str:
    payload = {
        "type": "google_capture",
        "sub": str(user_id),
        "org": str(org_id),
        "nonce": secrets.token_urlsafe(8),
        "exp": datetime.now(UTC) + STATE_TTL,
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def read_state(state: str, settings: Settings) -> tuple[UUID, UUID]:
    try:
        claims = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
        if claims.get("type") != "google_capture":
            raise ValueError
        return UUID(claims["sub"]), UUID(claims["org"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise PulseError("CAPTURE_STATE_INVALID", "O link de conexão expirou. Tente conectar de novo.") from exc


class CaptureService:
    def __init__(self, session: AsyncSession, organization_id: UUID, user_id: UUID, role: str) -> None:
        self.session = session
        self.organization_id = organization_id
        self.user_id = user_id
        self.role = role
        self.settings = get_settings()

    def _require_editor(self) -> None:
        if self.role == "VIEWER":
            raise ForbiddenError("CAPTURE_FORBIDDEN", "Seu acesso é somente leitura.")

    async def connection(self, create: bool = False) -> CaptureConnection | None:
        conn = await self.session.scalar(
            select(CaptureConnection).where(
                CaptureConnection.organization_id == self.organization_id, CaptureConnection.user_id == self.user_id
            )
        )
        if conn is None and create:
            conn = CaptureConnection(organization_id=self.organization_id, user_id=self.user_id)
            self.session.add(conn)
            await self.session.flush()
        return conn

    async def status(self, meeting_url: str | None = None) -> CaptureStatus:
        s = self.settings
        out = CaptureStatus(
            google_available=s.google_capture_enabled,
            realtime_drive_calendar=s.capture_push_enabled,
            realtime_gmail=bool(s.google_pubsub_topic) and s.capture_push_enabled,
            connected=False,
            meeting_webhook_url=meeting_url,
        )
        conn = await self.connection()
        owner = await self._cronograma_owner(conn)
        out.cronograma_owner = owner
        if conn is None:
            return out
        events = (
            await self.session.execute(
                select(CaptureEvent)
                .where(CaptureEvent.connection_id == conn.id)
                .where(CaptureEvent.source != "CERTAME")
                .order_by(CaptureEvent.updated_at.desc())
                .limit(15)
            )
        ).scalars()
        return out.model_copy(
            update={
                "connected": conn.google_status != "DISCONNECTED",
                "google_email": conn.google_email,
                "google_status": conn.google_status,
                "google_error": conn.google_error,
                "mode": conn.mode,
                "default_project_id": conn.default_project_id,
                "gmail_enabled": conn.gmail_enabled,
                "gmail_label": conn.gmail_label,
                "drive_enabled": conn.drive_enabled,
                "drive_folder_id": conn.drive_folder_id,
                "drive_folder_name": conn.drive_folder_name,
                "meet_notes_enabled": conn.meet_notes_enabled,
                "calendar_enabled": conn.calendar_enabled,
                "calendar_id": conn.calendar_id,
                "calendar_keyword": conn.calendar_keyword,
                "cronograma_enabled": conn.cronograma_enabled,
                "cronograma_file_id": conn.cronograma_file_id,
                "cronograma_file_name": conn.cronograma_file_name,
                "cronograma_horizon_days": conn.cronograma_horizon_days,
                "meeting_webhook_active": conn.meeting_token_hash is not None,
                "meeting_webhook_created_at": conn.meeting_token_created_at,
                "last_sync_at": conn.last_sync_at,
                "recent": [CaptureEventOut.model_validate(e, from_attributes=True) for e in events],
            }
        )

    async def _cronograma_owner(self, conn: CaptureConnection | None) -> str | None:
        """Name of the OTHER person who keeps the schedules on (one per workspace: no duplicate projects)."""
        from app.models.user import User

        stmt = (
            select(User.full_name)
            .join(CaptureConnection, CaptureConnection.user_id == User.id)
            .where(
                CaptureConnection.organization_id == self.organization_id,
                CaptureConnection.cronograma_enabled.is_(True),
                CaptureConnection.user_id != self.user_id,
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    # ------------------------------------------------------------------ Google OAuth

    def connect_url(self, login_hint: str | None) -> str:
        self._require_editor()
        if not self.settings.google_capture_enabled:
            raise PulseError("GOOGLE_NOT_CONFIGURED", "A integração com o Google ainda não foi configurada no servidor.")
        state = make_state(self.user_id, self.organization_id, self.settings)
        return google.authorization_url(
            self.settings.google_client_id, self.settings.google_oauth_redirect_uri, state, login_hint
        )

    @staticmethod
    async def complete_oauth(session: AsyncSession, code: str, state: str) -> CaptureConnection:
        settings = get_settings()
        user_id, org_id = read_state(state, settings)
        try:
            tok = await google.exchange_code(
                settings.google_client_id, settings.google_client_secret, settings.google_oauth_redirect_uri, code
            )
        except GoogleError as exc:
            raise PulseError("GOOGLE_OAUTH_FAILED", "O Google recusou a conexão. Tente novamente.") from exc
        granted = set((tok.get("scope") or "").split())
        missing = [sc for sc in google.SCOPES if sc.startswith("https://") and sc not in granted]
        conn = await session.scalar(
            select(CaptureConnection).where(
                CaptureConnection.organization_id == org_id, CaptureConnection.user_id == user_id
            )
        )
        if conn is None:
            conn = CaptureConnection(organization_id=org_id, user_id=user_id)
            session.add(conn)
        refresh = tok.get("refresh_token") or decrypt_secret(conn.google_refresh_token_enc)
        if not refresh:
            raise PulseError("GOOGLE_NO_REFRESH", "O Google não liberou acesso contínuo. Tente conectar de novo.")
        email = None
        try:
            email = (await GoogleApi(tok["access_token"]).userinfo()).get("email")
        except GoogleError:
            pass
        if conn.google_email and email and conn.google_email.lower() != email.lower():
            # Another account: cursors and channels of the old one are meaningless now.
            await sync.stop_everything(session, conn, None)
            conn.gmail_label_id = conn.gmail_history_id = conn.drive_page_token = conn.calendar_sync_token = None
        conn.google_email = email
        conn.google_refresh_token_enc = encrypt_secret(refresh)
        conn.google_access_token_enc = encrypt_secret(tok["access_token"])
        conn.google_access_expires_at = datetime.now(UTC) + timedelta(seconds=int(tok.get("expires_in", 3600)))
        conn.google_scopes = " ".join(sorted(granted))[:1000]
        conn.google_status = "ACTIVE"
        conn.google_error = (
            "Algumas permissões não foram concedidas; as fontes correspondentes não vão funcionar." if missing else None
        )
        await session.flush()
        return conn

    async def disconnect(self) -> None:
        conn = await self.connection()
        if conn is None:
            return
        api = None
        token = decrypt_secret(conn.google_refresh_token_enc)
        if conn.google_status == "ACTIVE":
            try:
                api = GoogleApi(await sync.access_token(self.session, conn, self.settings))
            except Exception:  # noqa: BLE001
                api = None
        await sync.stop_everything(self.session, conn, api)
        if token:
            try:
                await google.revoke(token)
            except Exception:  # noqa: BLE001
                pass
        conn.google_refresh_token_enc = conn.google_access_token_enc = None
        conn.google_access_expires_at = None
        conn.google_status, conn.google_error, conn.google_email = "DISCONNECTED", None, None
        conn.gmail_enabled = conn.drive_enabled = conn.meet_notes_enabled = conn.calendar_enabled = False
        conn.cronograma_enabled = False
        conn.gmail_label_id = conn.gmail_history_id = conn.drive_page_token = conn.calendar_sync_token = None
        await self.session.flush()

    # ------------------------------------------------------------------ settings

    async def update(self, payload: CaptureSettingsIn) -> CaptureConnection:
        self._require_editor()
        conn = await self.connection(create=True)
        assert conn is not None
        google_fields = (payload.gmail_enabled, payload.drive_enabled, payload.meet_notes_enabled,
                         payload.calendar_enabled, payload.cronograma_enabled)
        if any(google_fields) and conn.google_status != "ACTIVE":
            raise PulseError("GOOGLE_NOT_CONNECTED", "Conecte sua conta Google primeiro.")
        if payload.cronograma_enabled and not conn.cronograma_enabled:
            owner = await self._cronograma_owner(conn)
            if owner:
                raise PulseError(
                    "CRONOGRAMA_ALREADY_ON",
                    f"Os cronogramas já são capturados por {owner} neste espaço. Ligar de novo duplicaria os projetos.",
                )

        if payload.mode:
            conn.mode = payload.mode
        if payload.clear_default_project:
            conn.default_project_id = None
        elif payload.default_project_id:
            project = await self.session.get(Project, payload.default_project_id)
            if project is None or project.organization_id != self.organization_id:
                raise NotFoundError("PROJECT_NOT_FOUND", "Projeto não encontrado.")
            conn.default_project_id = project.id

        if payload.gmail_label is not None and payload.gmail_label.strip() != conn.gmail_label:
            conn.gmail_label = payload.gmail_label.strip()
            conn.gmail_label_id = conn.gmail_history_id = None
        if payload.calendar_id is not None and payload.calendar_id.strip() != conn.calendar_id:
            conn.calendar_id = payload.calendar_id.strip()
            conn.calendar_sync_token = None
        if payload.calendar_keyword is not None:
            conn.calendar_keyword = payload.calendar_keyword.strip() or None

        api: GoogleApi | None = None
        if conn.google_status == "ACTIVE":
            try:
                api = GoogleApi(await sync.access_token(self.session, conn, self.settings))
            except sync.CaptureAuthError as exc:
                raise PulseError("GOOGLE_RECONNECT", "Reconecte sua conta Google.") from exc

        if payload.drive_folder is not None:
            folder = parse_drive_folder(payload.drive_folder)
            if not folder:
                conn.drive_folder_id = conn.drive_folder_name = None
            elif folder != conn.drive_folder_id:
                if api is None:
                    raise PulseError("GOOGLE_NOT_CONNECTED", "Conecte sua conta Google primeiro.")
                try:
                    meta = await api.drive_file(folder)
                except GoogleError as exc:
                    raise google_problem(exc, "drive", "Pasta do Drive não encontrada ou sem acesso para esta conta.") from exc
                if meta.get("mimeType") != "application/vnd.google-apps.folder":
                    raise PulseError("DRIVE_NOT_A_FOLDER", "O link informado não é de uma pasta do Drive.")
                conn.drive_folder_id, conn.drive_folder_name = meta["id"], meta.get("name")

        cronograma_changed = False
        if payload.cronograma_file is not None:
            file_id = parse_drive_folder(payload.cronograma_file)
            if not file_id:
                conn.cronograma_file_id = conn.cronograma_file_name = None
            elif file_id != conn.cronograma_file_id:
                if api is None:
                    raise PulseError("GOOGLE_NOT_CONNECTED", "Conecte sua conta Google primeiro.")
                try:
                    meta = await api.drive_file(file_id)
                except GoogleError as exc:
                    raise google_problem(
                        exc, "drive", "Arquivo não encontrado ou sem acesso para esta conta. Confira se ela abre o link no Drive."
                    ) from exc
                if meta.get("mimeType") not in SCHEDULE_MIMES:
                    raise PulseError(
                        "CRONOGRAMA_FORMAT", "Use o cronogramas.json ou o alertas_2026.csv do Repositório IDECAN."
                    )
                await sync.drop_channel(self.session, conn, api, "CRONOGRAMA")
                conn.cronograma_file_id, conn.cronograma_file_name = meta["id"], meta.get("name")
                conn.cronograma_version = None
                cronograma_changed = True
        if payload.cronograma_horizon_days is not None and payload.cronograma_horizon_days != conn.cronograma_horizon_days:
            conn.cronograma_horizon_days = payload.cronograma_horizon_days
            cronograma_changed = True
        if payload.cronograma_enabled is not None:
            if payload.cronograma_enabled:
                if not conn.cronograma_file_id:
                    raise PulseError("CRONOGRAMA_FILE_REQUIRED", "Informe o arquivo de cronogramas do Drive.")
                cronograma_changed = cronograma_changed or not conn.cronograma_enabled
            conn.cronograma_enabled = payload.cronograma_enabled

        if payload.gmail_enabled is not None:
            conn.gmail_enabled = payload.gmail_enabled
        if payload.drive_enabled is not None:
            if payload.drive_enabled and not conn.drive_folder_id:
                raise PulseError("DRIVE_FOLDER_REQUIRED", "Informe a pasta do Drive que será a caixa de entrada.")
            conn.drive_enabled = payload.drive_enabled
        if payload.meet_notes_enabled is not None:
            conn.meet_notes_enabled = payload.meet_notes_enabled
        if payload.calendar_enabled is not None:
            conn.calendar_enabled = payload.calendar_enabled

        if api is not None:
            try:
                if conn.gmail_enabled and (not conn.gmail_label_id or not conn.gmail_history_id):
                    await sync.setup_gmail(self.session, conn, api, self.settings)
                if (conn.drive_enabled or conn.meet_notes_enabled) and not conn.drive_page_token:
                    conn.drive_page_token = await api.drive_start_page_token()
                if conn.calendar_enabled and conn.calendar_sync_token is None:
                    await sync.sync_calendar(self.session, conn, api, self.settings)
                await sync.ensure_watches(self.session, conn, api, self.settings)
                if conn.cronograma_enabled and cronograma_changed:
                    from app.services.capture import cronograma

                    # A big first import is split: up to 150 now, the rest by the tick (every minute).
                    await cronograma.sync_cronograma(
                        self.session, conn, api, self.settings, force=True,
                        budget=min(150, cronograma.MAX_TASKS_PER_SYNC),
                    )
                conn.google_error = None
            except ValueError as exc:
                raise PulseError("CAPTURE_CONFIG", str(exc)) from exc
            except GoogleError as exc:
                if exc.status == 404 and conn.calendar_enabled:
                    raise PulseError("CALENDAR_NOT_FOUND", "Agenda não encontrada nesta conta Google.") from exc
                raise PulseError(
                    "GOOGLE_API_ERROR", f"O Google respondeu com erro ({exc.status}). Tente novamente em instantes."
                ) from exc
        await self.session.flush()
        return conn

    # ------------------------------------------------------------------ meeting webhook

    async def create_meeting_link(self) -> str:
        self._require_editor()
        conn = await self.connection(create=True)
        assert conn is not None
        token = secrets.token_urlsafe(32)
        conn.meeting_token_hash = sha256_hex(token)
        conn.meeting_token_created_at = datetime.now(UTC)
        await self.session.flush()
        base = (self.settings.public_api_url or "").rstrip("/") or "https://SEU-BACKEND"
        return f"{base}/webhooks/meetings/{token}"

    async def revoke_meeting_link(self) -> None:
        conn = await self.connection()
        if conn is not None:
            conn.meeting_token_hash = None
            conn.meeting_token_created_at = None
            await self.session.flush()
