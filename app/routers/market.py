"""Piyasa fiyatları (backend.md Bölüm 13)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..schemas import MarketPrices
from ..security import get_current_user_id
from ..services import market_service

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/prices", response_model=MarketPrices)
async def prices(
    db: AsyncSession = Depends(get_db),
    _: object = Depends(get_current_user_id),
):
    # Günün kuru market_rate_history cache'ine de yazılır (mimari.md 4.2).
    return await market_service.fetch_prices(db)
