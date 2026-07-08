"""JWT üretimi/doğrulaması, şifre hash'leme ve auth bağımlılıkları."""
from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Optional, Tuple

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .database import get_db
from .errors import AppError
from .models import User
from .utils import now_utc

_bearer = HTTPBearer(auto_error=False)


# ─── Şifre ───────────────────────────────────────────────────
def hash_password(password: str) -> str:
    # bcrypt 72 byte sınırı
    pw = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# ─── JWT ─────────────────────────────────────────────────────
def _encode(sub: str, secret: str, ttl_seconds: int, token_type: str, jti: str) -> str:
    now = now_utc()
    payload = {
        "sub": sub,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def create_access_token(user_id: uuid.UUID) -> str:
    return _encode(
        str(user_id), settings.jwt_access_secret, settings.access_ttl_seconds, "access", uuid.uuid4().hex
    )


def create_refresh_token(user_id: uuid.UUID) -> Tuple[str, str, int]:
    """(token, jti, ttl_seconds) döner."""
    jti = uuid.uuid4().hex
    ttl = settings.refresh_ttl_seconds
    token = _encode(str(user_id), settings.jwt_refresh_secret, ttl, "refresh", jti)
    return token, jti, ttl


def decode_token(token: str, secret: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AppError(401, "token-expired", "Oturum süresi doldu. Lütfen tekrar giriş yapın.")
    except jwt.PyJWTError:
        raise AppError(401, "invalid-token", "Geçersiz oturum bilgisi.")
    if payload.get("type") != expected_type:
        raise AppError(401, "invalid-token", "Geçersiz oturum bilgisi.")
    return payload


# ─── Bağımlılıklar ───────────────────────────────────────────
async def get_current_user_id(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> uuid.UUID:
    if creds is None or not creds.credentials:
        raise AppError(401, "unauthorized", "Kimlik doğrulaması gerekli.")
    payload = decode_token(creds.credentials, settings.jwt_access_secret, "access")
    try:
        return uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise AppError(401, "invalid-token", "Geçersiz oturum bilgisi.")


async def get_current_user(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(401, "unauthorized", "Kimlik doğrulaması gerekli.")
    return user
