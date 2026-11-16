from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.redis import redis_manager
from app.core.security import decode_token, issued_before_password_change
from app.domain.enums import MembershipRole
from app.models.organization import Organization
from app.models.user import User
from app.repositories.organization import MembershipRepository, OrganizationRepository
from app.repositories.user import UserRepository

ACCESS_COOKIE_NAME = "pulse_access_token"
REFRESH_COOKIE_NAME = "pulse_refresh_token"

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated user + verified organization tenant context."""

    user: User
    organization: Organization
    role: str
    token_jti: str | None = None
    token_exp: int | None = None


async def get_current_auth(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthContext:
    raw_token: str | None = None
    if credentials is not None and credentials.credentials:
        raw_token = credentials.credentials
    else:
        raw_token = request.cookies.get(ACCESS_COOKIE_NAME)

    if not raw_token:
        raise UnauthorizedError()

    try:
        claims = decode_token(raw_token)
    except jwt.PyJWTError as exc:
        raise UnauthorizedError(code="INVALID_TOKEN", message="Invalid or expired token.") from exc

    if claims.get("type") != "access":
        raise UnauthorizedError(code="INVALID_TOKEN_TYPE", message="Invalid token type.")

    jti = claims.get("jti")
    if isinstance(jti, str) and await redis_manager.is_token_revoked(jti):
        raise UnauthorizedError(code="TOKEN_REVOKED", message="Session has been terminated.")

    try:
        user_id = UUID(claims["sub"])
        org_id = UUID(claims["org_id"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError(code="INVALID_TOKEN_CLAIMS", message="Invalid token claims.") from exc

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError(code="USER_INACTIVE", message="User account is inactive.")
    if issued_before_password_change(claims, user.password_changed_at):
        raise UnauthorizedError(code="SESSION_EXPIRED", message="Session ended after a password change.")

    membership = await MembershipRepository(session).get_user_membership(user.id, org_id)
    if membership is None:
        raise ForbiddenError(
            code="TENANT_ACCESS_DENIED",
            message="User does not have active membership in this organization.",
        )

    org = await OrganizationRepository(session).get_by_id(org_id)
    if org is None or not org.is_active:
        raise ForbiddenError(code="ORGANIZATION_INACTIVE", message="Organization is inactive.")

    # Lets the 500 handler attach API failures to the right workspace.
    request.state.organization_id = org.id
    request.state.user_id = user.id
    exp = claims.get("exp")
    return AuthContext(
        user=user,
        organization=org,
        role=membership.role,
        token_jti=jti if isinstance(jti, str) else None,
        token_exp=int(exp) if isinstance(exp, (int, float)) else None,
    )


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
