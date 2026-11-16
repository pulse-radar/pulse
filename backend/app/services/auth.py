import re
from uuid import UUID, uuid4

import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    issued_before_password_change,
    password_stamp,
    verify_password_or_dummy,
)
from app.domain.enums import MembershipRole
from app.models.organization import Membership, Organization
from app.models.user import User
from app.repositories.organization import MembershipRepository, OrganizationRepository
from app.repositories.user import UserRepository
from app.schemas.auth import (
    LoginRequest,
    OrganizationSummary,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "workspace"


class AuthService:
    """Handles user registration, authentication, and multi-tenant token issuance."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.orgs = OrganizationRepository(session)
        self.memberships = MembershipRepository(session)

    async def register(self, payload: RegisterRequest) -> TokenResponse:
        email = payload.email.strip().lower()
        existing = await self.users.get_by_email(email)
        if existing is not None:
            raise ConflictError(code="EMAIL_ALREADY_EXISTS", message="Email is already registered.")

        user = User(
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            is_active=True,
            is_verified=False,
        )
        await self.users.add(user)

        org_name = payload.organization_name.strip() if payload.organization_name else f"{user.full_name}'s Workspace"
        base_slug = _slugify(org_name)
        slug = f"{base_slug}-{uuid4().hex[:6]}"

        org = Organization(
            name=org_name,
            slug=slug,
            is_personal=payload.organization_name is None,
            is_active=True,
        )
        await self.orgs.add(org)

        membership = Membership(
            user_id=user.id,
            organization_id=org.id,
            role=MembershipRole.OWNER.value,
            is_active=True,
        )
        await self.memberships.add(membership)

        return self._build_token_response(user, org, membership.role)

    async def login(self, payload: LoginRequest) -> TokenResponse:
        user, org, role = await self.authenticate(payload)
        return self._build_token_response(user, org, role)

    async def authenticate(self, payload: LoginRequest) -> tuple[User, Organization, str]:
        """Password + account checks; returns who is logging in (tokens are issued separately)."""
        user = await self.users.get_by_email(payload.email)
        if not verify_password_or_dummy(payload.password, user.password_hash if user else None) or user is None:
            raise UnauthorizedError(code="INVALID_CREDENTIALS", message="Invalid email or password.")

        if not user.is_active:
            raise UnauthorizedError(code="USER_INACTIVE", message="User account is inactive.")

        membership = await self.memberships.get_default_for_user(user.id)
        if membership is None:
            raise UnauthorizedError(
                code="NO_ACTIVE_ORGANIZATION",
                message="No active organization membership found.",
            )

        org = await self.orgs.get_by_id(membership.organization_id)
        if org is None or not org.is_active:
            raise UnauthorizedError(
                code="ORGANIZATION_INACTIVE",
                message="Organization is inactive.",
            )

        return user, org, membership.role

    async def tokens_for_user(self, user: User) -> TokenResponse:
        """Tokens for the default workspace (after the 2-step code)."""
        membership = await self.memberships.get_default_for_user(user.id)
        org = await self.orgs.get_by_id(membership.organization_id) if membership else None
        if membership is None or org is None or not org.is_active:
            raise UnauthorizedError(code="NO_ACTIVE_ORGANIZATION", message="No active organization membership found.")
        return self._build_token_response(user, org, membership.role)

    async def refresh(self, refresh_token: str) -> TokenResponse:
        try:
            claims = decode_token(refresh_token)
        except jwt.PyJWTError as exc:
            raise UnauthorizedError(
                code="INVALID_REFRESH_TOKEN",
                message="Invalid or expired refresh token.",
            ) from exc

        if claims.get("type") != "refresh":
            raise UnauthorizedError(code="INVALID_TOKEN_TYPE", message="Invalid token type.")

        user_id = UUID(claims["sub"])
        org_id = UUID(claims["org_id"])

        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError(code="USER_INACTIVE", message="User account is inactive.")
        if issued_before_password_change(claims, user.password_changed_at):
            raise UnauthorizedError(code="SESSION_EXPIRED", message="Session ended after a password change.")

        membership = await self.memberships.get_user_membership(user.id, org_id)
        if membership is None:
            raise UnauthorizedError(
                code="MEMBERSHIP_INACTIVE",
                message="Organization membership is no longer active.",
            )

        org = await self.orgs.get_by_id(org_id)
        if org is None or not org.is_active:
            raise UnauthorizedError(
                code="ORGANIZATION_INACTIVE",
                message="Organization is inactive.",
            )

        return self._build_token_response(user, org, membership.role)

    @staticmethod
    def _build_token_response(user: User, org: Organization, role: str) -> TokenResponse:
        settings = get_settings()
        stamp = password_stamp(user.password_changed_at)
        access_token = create_access_token(
            subject=user.id,
            organization_id=org.id,
            role=role,
            pwc=stamp,
        )
        refresh_token = create_refresh_token(
            subject=user.id,
            organization_id=org.id,
            pwc=stamp,
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
            organization=OrganizationSummary(
                id=org.id,
                name=org.name,
                slug=org.slug,
                is_personal=org.is_personal,
                role=role,
            ),
        )

