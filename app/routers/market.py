"""Piyasa fiyatları (backend.md Bölüm 13)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..schemas import MarketPrices
from ..security import get_current_user_id
from ..services import market_service

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/prices", response_model=MarketPrices)
async def prices(_: object = Depends(get_current_user_id)):
    return await market_service.fetch_prices()
