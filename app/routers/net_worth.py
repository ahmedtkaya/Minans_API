"""Alım gücü karnesi endpoint'leri (mimari.md Bölüm 4.4).

Ayrı router: bu grup yazma da yapıyor ve kendi domain servisi var.
"""
from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import SessionLocal, get_db
from ..models import NetWorthSnapshot
from ..schemas import BackfillResponse, NetWorthReport, NetWorthSnapshotOut
from ..security import get_current_user_id
from ..serializers import net_worth_snapshot_out
from ..services import groq_service, net_worth_service

router = APIRouter(prefix="/api/net-worth", tags=["net-worth"])

# Aynı kullanıcı için eşzamanlı backfill koşusunu engelleyen bellek-içi kilit.
_backfill_running: set[uuid.UUID] = set()
_BACKFILL_SYNC_WAIT_SECONDS = 3.0


@router.get("/report", response_model=NetWorthReport)
async def report(
    months: int = Query(6, ge=1, le=36),
    compareMonths: int = Query(3, ge=1, le=12),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    data = await net_worth_service.build_report(db, user_id, months, compareMonths)
    # AI yorumu zorunlu bağımlılık değil; hata olursa rapor yine döner.
    try:
        data["insight"] = await groq_service.get_net_worth_insight(
            db, user_id, data["currentMonth"], data["series"], data["breakdown"]
        )
    except Exception:
        data["insight"] = None
    return data


@router.get("/snapshots", response_model=list[NetWorthSnapshotOut])
async def snapshots(
    limit: int = Query(24, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    rows = (
        (
            await db.execute(
                select(NetWorthSnapshot)
                .where(NetWorthSnapshot.user_id == user_id)
                .order_by(NetWorthSnapshot.month_key.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [net_worth_snapshot_out(s) for s in rows]


async def _run_backfill_bg(user_id: uuid.UUID) -> dict:
    """Arka plan backfill'i kendi session'ı ile çalışır."""
    try:
        async with SessionLocal() as session:
            return await net_worth_service.run_backfill(session, user_id)
    finally:
        _backfill_running.discard(user_id)


@router.post("/backfill", response_model=BackfillResponse)
async def backfill(
    response: Response,
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    """Tek seferlik geçmiş doldurma, idempotent.

    İşlem 3 saniyeyi aşarsa 202 Accepted + {"status": "processing"} döner;
    istemci GET /report ile yoklar (mimari.md Bölüm 5).
    """
    if user_id in _backfill_running:
        response.status_code = status.HTTP_202_ACCEPTED
        return {"status": "processing"}

    _backfill_running.add(user_id)
    task = asyncio.create_task(_run_backfill_bg(user_id))
    done, _ = await asyncio.wait({task}, timeout=_BACKFILL_SYNC_WAIT_SECONDS)
    if not done:
        response.status_code = status.HTTP_202_ACCEPTED
        return {"status": "processing"}

    exc = task.exception()
    if exc is not None:
        raise exc
    return task.result()
