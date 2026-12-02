"""Password hashing (argon2id) and JWT access/refresh tokens."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

_hasher = PasswordHasher()  # argon2id with library defaults (memory-hard)
# Pre-computed hash so that "unknown email" and "wrong password" take similar time (no user enumeration by timing).
_DUMMY_HASH = _hasher.hash("timing-equaliser-not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class Principal:
    """The authenticated caller. tenant_id comes ONLY from the signed token, never from request input."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role: str
    email: str


def create_access_token(p: Principal) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    claims = {
        "sub": str(p.user_id),
        "tid": str(p.tenant_id),
        "role": p.role,
        "email": p.email,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_minutes),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(claims, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> Principal:
    s = get_settings()
    claims = jwt.decode(
        token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub", "tid"]}
    )
    if claims.get("type") != "access":
        raise jwt.InvalidTokenError("not an access token")
    return Principal(
        uuid.UUID(claims["sub"]), uuid.UUID(claims["tid"]), claims["role"], claims.get("email", "")
    )


def new_refresh_token() -> tuple[str, str]:
    """Return (opaque token for the client, sha256 hash stored in DB)."""
    token = secrets.token_urlsafe(48)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
