"""JWT and password security utilities for Auth Service."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import bcrypt
from app.core.config import get_settings
from jose import jwt

settings = get_settings()

# ── Password hashing ───────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    pwd_bytes = plain.encode("utf-8")[:72]
    salt = bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    pwd_bytes = plain.encode("utf-8")[:72]
    hashed_bytes = hashed.encode("utf-8")
    return bcrypt.checkpw(pwd_bytes, hashed_bytes)


# ── JWT key loading ────────────────────────────────────────────────────────────

def _load_private_key() -> str:
    path = Path(settings.JWT_PRIVATE_KEY_PATH)
    if path.exists():
        return path.read_text()
    dev_key_path = Path("/tmp/dev_jwt_private.pem")
    if dev_key_path.exists():
        return dev_key_path.read_text()
    
    # Fallback for local dev: generate & persist key
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
    try:
        dev_key_path.write_text(pem)
    except Exception:  # noqa: BLE001, S110
        pass
    return pem


def _load_public_key() -> str:
    path = Path(settings.JWT_PUBLIC_KEY_PATH)
    if path.exists():
        return path.read_text()
    dev_pub_path = Path("/tmp/dev_jwt_public.pem")
    if dev_pub_path.exists():
        return dev_pub_path.read_text()
    
    # Derive from private key
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    priv = load_pem_private_key(_load_private_key().encode(), password=None)
    pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    try:
        dev_pub_path.write_text(pem)
    except Exception:  # noqa: BLE001, S110
        pass
    return pem


_PRIVATE_KEY: str | None = None
_PUBLIC_KEY: str | None = None


def get_private_key() -> str:
    global _PRIVATE_KEY
    if _PRIVATE_KEY is None:
        _PRIVATE_KEY = _load_private_key()
    return _PRIVATE_KEY


def get_public_key() -> str:
    global _PUBLIC_KEY
    if _PUBLIC_KEY is None:
        _PUBLIC_KEY = _load_public_key()
    return _PUBLIC_KEY


# ── Token creation ─────────────────────────────────────────────────────────────

def create_access_token(user_id: str, email: str, role: str, extra: dict | None = None) -> tuple[str, str]:
    """Returns (token, jti)."""
    jti = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "role": role,
        "jti": jti,
        "iat": now,
        "exp": expire,
        "type": "access",
        **(extra or {}),
    }
    token = jwt.encode(payload, get_private_key(), algorithm=settings.JWT_ALGORITHM)
    return token, jti


def create_refresh_token(user_id: str) -> tuple[str, str]:
    """Returns (token, jti)."""
    jti = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    payload: dict[str, Any] = {
        "sub": user_id,
        "jti": jti,
        "iat": now,
        "exp": expire,
        "type": "refresh",
    }
    token = jwt.encode(payload, get_private_key(), algorithm=settings.JWT_ALGORITHM)
    return token, jti


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT. Raises JWTError on failure."""
    return jwt.decode(token, get_public_key(), algorithms=[settings.JWT_ALGORITHM])


def get_public_key_pem() -> str:
    """Expose public key for Gateway service verification."""
    return get_public_key()
