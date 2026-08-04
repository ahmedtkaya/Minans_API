"""Auth endpoint'leri (backend.md Bölüm 3)."""
from __future__ import annotations

import re
import time
import uuid
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..errors import AppError
from ..models import RefreshToken, User
from ..schemas import (
    AuthResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    LogoutRequest,
    OpeningBalanceRequest,
    OpeningBalanceResponse,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserOut,
)
from ..security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from ..config import settings
from ..serializers import user_out
from ..utils import now_utc

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Basit bellek-içi login deneme sınırlayıcı (429 için).
_MAX_ATTEMPTS = 8
_WINDOW_SECONDS = 300
_attempts: dict[str, list[float]] = defaultdict(list)


def _check_rate_limit(email: str) -> None:
    now = time.time()
    hits = [t for t in _attempts[email] if now - t < _WINDOW_SECONDS]
    _attempts[email] = hits
    if len(hits) >= _MAX_ATTEMPTS:
        raise AppError(
            429, "too-many-requests", "Çok fazla deneme yapıldı. Lütfen daha sonra tekrar deneyin."
        )


def _record_attempt(email: str) -> None:
    _attempts[email].append(time.time())


async def _persist_refresh(db: AsyncSession, user_id: uuid.UUID) -> str:
    token, jti, ttl = create_refresh_token(user_id)
    db.add(
        RefreshToken(
            user_id=user_id,
            jti=jti,
            revoked=0,
            expires_at=now_utc() + timedelta(seconds=ttl),
        )
    )
    return token


async def _issue_tokens(db: AsyncSession, user: User) -> AuthResponse:
    access = create_access_token(user.id)
    refresh = await _persist_refresh(db, user.id)
    await db.commit()
    return AuthResponse(
        user=UserOut(**user_out(user)), accessToken=access, refreshToken=refresh
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    email = body.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise AppError(400, "invalid-email", "Geçersiz e-posta adresi.")
    if len(body.password) < 6:
        raise AppError(400, "weak-password", "Şifre en az 6 karakter olmalı.")

    exists = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if exists is not None:
        raise AppError(409, "email-already-in-use", "Bu e-posta zaten kullanımda.")

    user = User(
        first_name=body.firstName.strip(),
        last_name=body.lastName.strip(),
        email=email,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    await db.flush()
    return await _issue_tokens(db, user)


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    email = body.email.strip().lower()
    _check_rate_limit(email)

    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        _record_attempt(email)
        raise AppError(404, "user-not-found", "Kullanıcı bulunamadı.")
    if not verify_password(body.password, user.password_hash):
        _record_attempt(email)
        raise AppError(401, "invalid-credential", "E-posta veya şifre hatalı.")

    _attempts.pop(email, None)
    return await _issue_tokens(db, user)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_token(body.refreshToken, settings.jwt_refresh_secret, "refresh")
    jti = payload.get("jti")
    user_id = uuid.UUID(payload["sub"])

    row = (
        await db.execute(select(RefreshToken).where(RefreshToken.jti == jti))
    ).scalar_one_or_none()
    if row is None or row.revoked:
        raise AppError(401, "invalid-token", "Geçersiz oturum bilgisi.")

    # Rotasyon: eski token'ı iptal et, yenisini üret.
    row.revoked = 1
    access = create_access_token(user_id)
    new_refresh = await _persist_refresh(db, user_id)
    await db.commit()
    return TokenPair(accessToken=access, refreshToken=new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: LogoutRequest, db: AsyncSession = Depends(get_db)):
    try:
        payload = decode_token(body.refreshToken, settings.jwt_refresh_secret, "refresh")
    except AppError:
        return  # Geçersiz token'da sessiz 204.
    row = (
        await db.execute(select(RefreshToken).where(RefreshToken.jti == payload.get("jti")))
    ).scalar_one_or_none()
    if row is not None:
        row.revoked = 1
        await db.commit()
    return


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return UserOut(**user_out(user))


@router.post("/change-password", response_model=TokenPair)
async def change_password(
    body: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mevcut şifreyi doğrulayıp yenisiyle değiştirir.

    Güvenlik gereği kullanıcının tüm refresh token'ları iptal edilir
    (diğer cihazlar düşer); bu cihaz için yeni bir token çifti döner.
    """
    if not verify_password(body.currentPassword, user.password_hash):
        raise AppError(400, "invalid-current-password", "Mevcut şifre hatalı.")
    if len(body.newPassword) < 6:
        raise AppError(400, "weak-password", "Şifre en az 6 karakter olmalı.")
    if body.newPassword == body.currentPassword:
        raise AppError(400, "same-password", "Yeni şifre mevcut şifreyle aynı olamaz.")

    user.password_hash = hash_password(body.newPassword)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked == 0)
        .values(revoked=1)
    )
    access = create_access_token(user.id)
    new_refresh = await _persist_refresh(db, user.id)
    await db.commit()
    return TokenPair(accessToken=access, refreshToken=new_refresh)


@router.patch("/me/opening-balance", response_model=OpeningBalanceResponse)
async def set_opening_balance(
    body: OpeningBalanceRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Açılış bakiyesi + tarihi (mimari.md Bölüm 4.4).

    Bakiye değişince tüm net değer serisi kayar; mevcut snapshot'lar silinir
    ve sonraki rapor isteğinde yeniden hesaplanır (mimari.md Bölüm 9).
    """
    from decimal import Decimal

    from ..services import net_worth_service

    user.opening_balance = Decimal(str(body.openingBalance))
    user.opening_balance_date = body.openingBalanceDate
    await net_worth_service.reset_snapshots(db, user.id)
    await db.commit()
    return {
        "openingBalance": float(user.opening_balance),
        "openingBalanceDate": user.opening_balance_date,
    }


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: DeleteAccountRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Hesabı kalıcı olarak siler. Onay metni "delete" olmalıdır.

    users satırı silinince tüm veriler (transactions, goals, assets, cards,
    refresh_tokens vb.) ON DELETE CASCADE ile birlikte silinir.
    """
    if body.confirmation.strip().lower() != "delete":
        raise AppError(
            400,
            "invalid-confirmation",
            'Hesabı silmek için onay alanına "delete" yazmalısınız.',
        )

    _attempts.pop(user.email, None)
    await db.delete(user)
    await db.commit()
    return
