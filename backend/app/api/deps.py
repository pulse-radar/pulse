from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.domain.enums import MembershipRole
from app.models.organization import Organization
from app.models.user import User
from app.repositories.organization import MembershipRepository, OrganizationRepository
from app.repositories.user import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated user + verified organization tenant context."""

    user: User
    organization: Organization
    role: str


async def get_current_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()

    try:
        claims = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise UnauthorizedError(code="INVALID_TOKEN", message="Invalid or expired token.") from exc

    if claims.get("type") != "access":
        raise UnauthorizedError(code="INVALID_TOKEN_TYPE", message="Invalid token type.")

    try:
        user_id = UUID(claims["sub"])
        org_id = UUID(claims["org_id"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError(code="INVALID_TOKEN_CLAIMS", message="Invalid token claims.") from exc

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError(code="USER_INACTIVE", message="User account is inactive.")

    membership = await MembershipRepository(session).get_user_membership(user.id, org_id)
    if membership is None:
        raise ForbiddenError(
            code="TENANT_ACCESS_DENIED",
            message="User does not have active membership in this organization.",
        )

    org = await OrganizationRepository(session).get_by_id(org_id)
    if org is None or not org.is_active:
        raise ForbiddenError(code="ORGANIZATION_INACTIVE", message="Organization is inactive.")

    return AuthContext(user=user, organization=org, role=membership.role)


def require_roles(*allowed_roles: MembershipRole):
    """Dependency factory enforcing backend RBAC authorization."""
    allowed_values = {role.value for role in allowed_roles}

    async def _guard(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if auth.role not in allowed_values:
            raise ForbiddenError(
                code="INSUFFICIENT_PERMISSIONS",
                message="You do not have permission to perform this action.",
            )
        return auth

    return _guard

