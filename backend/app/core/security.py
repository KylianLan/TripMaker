from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()

EMAIL_VERIFICATION_TTL_HOURS = 48
ACCESS_TOKEN_PREFIX = "tm_"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_utc_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    aware = ensure_utc(dt)
    assert aware is not None
    return aware.strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _password_hash.verify(plain_password, password_hash)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_access_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex_hash)."""
    raw = f"{ACCESS_TOKEN_PREFIX}{secrets.token_hex(20)}"
    return raw, hash_token(raw)


def generate_email_verification_token() -> tuple[str, str, datetime]:
    """Return (raw_token, sha256_hex_hash, expires_at_utc)."""
    raw = secrets.token_urlsafe(32)
    expires_at = utc_now() + timedelta(hours=EMAIL_VERIFICATION_TTL_HOURS)
    return raw, hash_token(raw), expires_at
