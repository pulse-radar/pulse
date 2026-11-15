from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_stamp(password_changed_at: datetime | None) -> int:
    """Version marker of the current password (0 = never changed), embedded in every JWT."""
    if password_changed_at is None:
        return 0
    changed = password_changed_at if password_changed_at.tzinfo else password_changed_at.replace(tzinfo=UTC)
    return int(changed.timestamp() * 1000)


def issued_before_password_change(claims: dict, password_changed_at: datetime | None) -> bool:
    """True when a JWT was issued for an older password (session must be dropped).

    Uses an exact stamp claim instead of `iat` (whole seconds), so a login and a
    password change within the same second are still told apart. Tokens without the
    claim count as stamp 0, i.e. valid only while the password was never changed.
    """
    return int(claims.get("pwc", 0)) != password_stamp(password_changed_at)


# Pre-computed hash used to keep login timing identical for unknown e-mails.
_DUMMY_HASH: str | None = None


def verify_password_or_dummy(plain_password: str, password_hash: str | None) -> bool:
    """Always runs one Argon2 verification so response time does not reveal unknown accounts."""
    global _DUMMY_HASH
    if password_hash is None:
        if _DUMMY_HASH is None:
            _DUMMY_HASH = _password_hasher.hash("pulse-timing-equalizer")
        verify_password(plain_password, _DUMMY_HASH)
        return False
    return verify_password(plain_password, password_hash)


def create_access_token(
    subject: UUID | str,
    organization_id: UUID | str,
    role: str,
    expires_delta: timedelta | None = None,
    pwc: int = 0,
) -> str:
    """Create a signed JWT access token containing user and tenant context."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload: dict[str, Any] = {
        "sub": str(subject),
        "org_id": str(organization_id),
        "role": role,
        "type": "access",
        "pwc": pwc,
        "jti": str(uuid4()),
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_refresh_token(
    subject: UUID | str,
    organization_id: UUID | str,
    expires_delta: timedelta | None = None,
    pwc: int = 0,
) -> str:
    """Create a signed JWT refresh token."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(days=settings.refresh_token_expire_days)
    )
    payload: dict[str, Any] = {
        "sub": str(subject),
        "org_id": str(organization_id),
        "type": "refresh",
        "pwc": pwc,
        "jti": str(uuid4()),
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token. Raises jwt.PyJWTError on invalid/expired tokens."""
    settings = get_settings()
    return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])

