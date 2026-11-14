from uuid import uuid4

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_argon2_password_hash_and_verify() -> None:
    raw = "PulseStrongPassword!2026"
    hashed = hash_password(raw)

    assert hashed != raw
    assert hashed.startswith("$argon2")
    assert verify_password(raw, hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_access_and_refresh_tokens() -> None:
    user_id = uuid4()
    org_id = uuid4()

    access = create_access_token(subject=user_id, organization_id=org_id, role="OWNER")
    refresh = create_refresh_token(subject=user_id, organization_id=org_id)

    access_claims = decode_token(access)
    assert access_claims["sub"] == str(user_id)
    assert access_claims["org_id"] == str(org_id)
    assert access_claims["role"] == "OWNER"
    assert access_claims["type"] == "access"

    refresh_claims = decode_token(refresh)
    assert refresh_claims["sub"] == str(user_id)
    assert refresh_claims["org_id"] == str(org_id)
    assert refresh_claims["type"] == "refresh"

