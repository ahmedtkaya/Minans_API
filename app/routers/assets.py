"""Varlıklar (backend.md Bölüm 9)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..models import Asset, AssetTxType
from ..schemas import (
    AssetCreate,
    AssetMonthlyStats,
    AssetOut,
    AssetSellRequest,
    AssetSellResponse,
    TotalValueResponse,
)
from ..security import get_current_user_id
from ..serializers import asset_out
from ..services import asset_service
from ..utils import to_utc

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.get("", response_model=list[AssetOut])
async def list_assets(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = select(Asset).where(Asset.user_id == user_id).order_by(Asset.date.desc())
    return [asset_out(a) for a in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
async def create_asset(
    body: AssetCreate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    asset = Asset(
        user_id=user_id,
        type=body.type,
        quantity=body.quantity,
        buy_price=body.buyPrice,
        transaction_type=AssetTxType.buy,
        date=to_utc(body.date),
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return asset_out(asset)


@router.post("/sell", response_model=AssetSellResponse)
async def sell_asset(
    body: AssetSellRequest,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return await asset_service.sell_asset(
        db, user_id, body.type, body.sellQuantity, body.sellPrice
    )


@router.get("/total-value", response_model=TotalValueResponse)
async def total_value(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return {"totalValue": await asset_service.get_total_value(db, user_id)}


@router.get("/monthly-stats", response_model=AssetMonthlyStats)
async def monthly_stats(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return await asset_service.get_monthly_stats(db, user_id)
