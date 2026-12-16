"""Symmetric encryption for third-party credentials kept in the database (Google tokens)."""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


@lru_cache
def _fernet(key: str, secret: str) -> Fernet:
    if key:
        return Fernet(key.encode())
    derived = hashlib.sha256(b"pulse-capture-v1:" + secret.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def _current() -> Fernet:
    s = get_settings()
    return _fernet(s.capture_encryption_key, s.secret_key)


def encrypt_secret(value: str) -> str:
    return _current().encrypt(value.encode()).decode()


def decrypt_secret(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _current().decrypt(value.encode()).decode()
    except InvalidToken:
        return None  # key rotated: the person reconnects the account


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
