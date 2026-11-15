"""Workspace member profile: name, phone, department, photo and WhatsApp (confirmed by "SIM")."""

import hashlib
import io
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, PulseError
from app.integrations.storage.base import StorageProvider
from app.integrations.whatsapp.base import WhatsAppGateway
from app.models.notification import NotificationPreference
from app.models.organization import Membership, Organization
from app.models.user import User, WhatsAppVerification
from app.services.whatsapp import normalize_phone

ADMIN_ROLES = frozenset({"OWNER", "ADMIN"})
REPLY_TTL = timedelta(days=7)
AVATAR_MAX_BYTES = 5 * 1024 * 1024
AVATAR_SIZE = 256
AVATAR_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
_UNSET = object()


def whatsapp_status(user: User, pending: WhatsAppVerification | None) -> str:
    if user.whatsapp_phone and user.whatsapp_verified_at is not None:
        return "confirmed"
    return "pending" if pending is not None else "none"


def process_avatar(raw: bytes) -> bytes:
    """Validate an uploaded image and return a 256x256 WEBP (EXIF stripped, centered crop)."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not raw:
        raise PulseError(code="AVATAR_EMPTY", message="Envie uma imagem.", status_code=422)
    if len(raw) > AVATAR_MAX_BYTES:
        raise PulseError(code="AVATAR_TOO_LARGE", message="A foto deve ter no máximo 5 MB.", status_code=413)
    Image.MAX_IMAGE_PIXELS = 40_000_000  # decompression-bomb guard
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            if probe.format not in AVATAR_FORMATS:
                raise PulseError(code="AVATAR_FORMAT", message="Use JPG, PNG ou WEBP.", status_code=422)
            probe.verify()
        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
            img = ImageOps.fit(img, (AVATAR_SIZE, AVATAR_SIZE), method=Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="WEBP", quality=85, method=4)
            return out.getvalue()
    except PulseError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise PulseError(code="AVATAR_INVALID", message="Não consegui ler essa imagem.", status_code=422) from exc


def avatar_url_for(user_id: UUID, key: str) -> str:
    version = hashlib.sha256(key.encode()).hexdigest()[:10]
    return f"/api/v1/users/{user_id}/avatar?v={version}"


class MemberProfileService:
    def __init__(
        self,
        session: AsyncSession,
        organization_id: UUID,
        gateway: WhatsAppGateway | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.gateway = gateway
        self.settings = settings or get_settings()

    async def member(self, user_id: UUID) -> tuple[User, Membership]:
        row = (
            await self.session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(Membership.organization_id == self.organization_id, User.id == user_id)
            )
        ).first()
        if row is None:
            raise NotFoundError(code="MEMBER_NOT_FOUND", message="Membro não encontrado.")
        return row[0], row[1]

    @staticmethod
    def ensure_can_edit(actor_id: UUID, actor_role: str, target_id: UUID) -> None:
        if actor_id != target_id and actor_role not in ADMIN_ROLES:
            raise ForbiddenError(code="INSUFFICIENT_PERMISSIONS", message="Só administradores editam outros membros.")

    async def pending_reply(self, user_id: UUID) -> WhatsAppVerification | None:
        return await self.session.scalar(
            select(WhatsAppVerification)
            .where(
                WhatsAppVerification.user_id == user_id,
                WhatsAppVerification.method == "REPLY",
                WhatsAppVerification.used_at.is_(None),
                WhatsAppVerification.expires_at > datetime.now(UTC),
            )
            .order_by(WhatsAppVerification.created_at.desc())
            .limit(1)
        )

    async def update(
        self,
        *,
        actor: User,
        actor_role: str,
        target_id: UUID,
        full_name=_UNSET,
        phone=_UNSET,
        department=_UNSET,
        whatsapp=_UNSET,
    ) -> dict:
        self.ensure_can_edit(actor.id, actor_role, target_id)
        user, membership = await self.member(target_id)
        invite_sent = None

        if full_name is not _UNSET:
            name = (full_name or "").strip()
            if not 2 <= len(name) <= 150:
                raise PulseError(code="INVALID_NAME", message="Informe o nome completo.", status_code=422)
            user.full_name = name
        if phone is not _UNSET:
            user.phone = normalize_phone(phone) if (phone or "").strip() else None
        if department is not _UNSET:
            membership.department = (department or "").strip()[:120] or None
        if whatsapp is not _UNSET:
            if actor.id == target_id:
                raise PulseError(
                    code="USE_CODE_FLOW",
                    message="Para o seu próprio número, confirme pelo código em Meu perfil.",
                    status_code=422,
                )
            if actor_role not in ADMIN_ROLES:
                raise ForbiddenError(code="INSUFFICIENT_PERMISSIONS", message="Apenas administradores.")
            invite_sent = await self._set_member_whatsapp(actor, user, (whatsapp or "").strip())

        await self.session.flush()
        return {"invite_sent": invite_sent}

    async def _set_member_whatsapp(self, actor: User, user: User, raw: str) -> bool | None:
        now = datetime.now(UTC)
        await self.session.execute(
            update(WhatsAppVerification)
            .where(WhatsAppVerification.user_id == user.id, WhatsAppVerification.used_at.is_(None))
            .values(used_at=now)
        )
        if not raw:
            user.whatsapp_phone = None
            user.whatsapp_verified_at = None
            await self.session.execute(
                update(NotificationPreference)
                .where(NotificationPreference.user_id == user.id)
                .values(whatsapp_enabled=False)
            )
            return None

        phone = normalize_phone(raw)
        if user.whatsapp_phone == phone and user.whatsapp_verified_at is not None:
            return None  # already confirmed

        recent = await self.session.scalar(
            select(func.count(WhatsAppVerification.id)).where(
                WhatsAppVerification.user_id == user.id,
                WhatsAppVerification.created_at >= now - timedelta(hours=1),
            )
        )
        if int(recent or 0) >= self.settings.whatsapp_verification_max_per_hour:
            raise PulseError(
                code="WHATSAPP_RATE_LIMITED", message="Muitos convites seguidos. Tente mais tarde.", status_code=429
            )

        # A new number must be confirmed again by its owner.
        user.whatsapp_phone = None
        user.whatsapp_verified_at = None
        self.session.add(
            WhatsAppVerification(
                user_id=user.id,
                phone=phone,
                code_hash=hashlib.sha256(secrets.token_bytes(16)).hexdigest(),
                expires_at=now + REPLY_TTL,
                attempts=0,
                method="REPLY",
                organization_id=self.organization_id,
            )
        )
        await self.session.flush()
        return await self.send_invite(actor, user, phone)

    async def send_invite(self, actor: User, user: User, phone: str) -> bool:
        if self.gateway is None or not self.gateway.status().can_send:
            return False
        org_name = await self.session.scalar(select(Organization.name).where(Organization.id == self.organization_id))
        first = user.full_name.split()[0] if user.full_name else ""
        result = await self.gateway.send_text(
            phone,
            f"Olá, {first}! 👋\n"
            f"{actor.full_name} cadastrou este número no *PULSE* ({org_name}) para você receber aqui "
            "os lembretes das suas tarefas.\n\n"
            "Responda *SIM* para confirmar ou *NÃO* se não quiser receber.",
        )
        if not result.success and not result.retryable:
            raise PulseError(code="PHONE_NOT_ON_WHATSAPP", message="Este número não tem WhatsApp.", status_code=422)
        return result.success

    async def resend_invite(self, actor: User, actor_role: str, target_id: UUID) -> bool:
        if actor_role not in ADMIN_ROLES:
            raise ForbiddenError(code="INSUFFICIENT_PERMISSIONS", message="Apenas administradores.")
        user, _ = await self.member(target_id)
        pending = await self.pending_reply(user.id)
        if pending is None:
            raise PulseError(code="NO_PENDING_INVITE", message="Não há confirmação pendente.", status_code=409)
        return await self.send_invite(actor, user, pending.phone)

    # ------------------------------------------------------------------ photo
    async def set_avatar(
        self, *, actor_id: UUID, actor_role: str, target_id: UUID, raw: bytes, storage: StorageProvider
    ) -> User:
        self.ensure_can_edit(actor_id, actor_role, target_id)
        user, _ = await self.member(target_id)
        image = process_avatar(raw)
        key = f"avatars/{user.id}/{uuid.uuid4().hex}.webp"
        await storage.put_object(key, image, "image/webp")
        old = user.avatar_key
        user.avatar_key = key
        user.avatar_url = avatar_url_for(user.id, key)
        await self.session.flush()
        if old:
            try:
                await storage.delete_object(old)
            except Exception:  # noqa: BLE001 — an orphan file is harmless
                pass
        return user

    async def remove_avatar(
        self, *, actor_id: UUID, actor_role: str, target_id: UUID, storage: StorageProvider
    ) -> User:
        self.ensure_can_edit(actor_id, actor_role, target_id)
        user, _ = await self.member(target_id)
        old, user.avatar_key, user.avatar_url = user.avatar_key, None, None
        await self.session.flush()
        if old:
            try:
                await storage.delete_object(old)
            except Exception:  # noqa: BLE001
                pass
        return user


async def confirm_reply(session: AsyncSession, phone_candidates: list[str], accept: bool) -> tuple[User, str] | None:
    """Handle "SIM"/"NÃO" sent to the PULSE number for a pending admin registration."""
    from app.services.notifications import NotificationService

    pending = await session.scalar(
        select(WhatsAppVerification)
        .where(
            WhatsAppVerification.phone.in_(phone_candidates),
            WhatsAppVerification.method == "REPLY",
            WhatsAppVerification.used_at.is_(None),
            WhatsAppVerification.expires_at > datetime.now(UTC),
        )
        .order_by(WhatsAppVerification.created_at.desc())
        .limit(1)
    )
    if pending is None:
        return None
    user = await session.get(User, pending.user_id)
    if user is None or not user.is_active:
        return None
    now = datetime.now(UTC)
    pending.used_at = now
    org_name = ""
    if accept:
        user.whatsapp_phone = pending.phone
        user.whatsapp_verified_at = now
        user.whatsapp_org_id = pending.organization_id
        if pending.organization_id is not None:
            pref_id = (await NotificationService(session, pending.organization_id).get_preferences(user.id)).id
            pref = await session.get(NotificationPreference, pref_id)
            if pref is not None:
                pref.whatsapp_enabled = True
            org_name = await session.scalar(
                select(Organization.name).where(Organization.id == pending.organization_id)
            ) or ""
    await session.flush()
    return user, org_name
