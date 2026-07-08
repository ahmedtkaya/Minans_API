"""Varlık şemaları (backend.md Bölüm 9)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from ..models import AssetTxType
from ..utils import UtcDatetime
from .common import ORMModel


class AssetCreate(BaseModel):
    type: str
    quantity: float = Field(gt=0)
    buyPrice: float
    date: UtcDatetime


class AssetOut(ORMModel):
    id: str
    type: str
    quantity: float
    buyPrice: float
    transactionType: AssetTxType
    date: UtcDatetime


class AssetSellRequest(BaseModel):
    type: str
    sellQuantity: float = Field(gt=0)
    sellPrice: float = Field(ge=0)


class AssetSellResponse(BaseModel):
    soldQuantity: float
    soldPrice: float
    incomeTransactionId: str


class TotalValueResponse(BaseModel):
    totalValue: float


class AssetMonthlyStats(BaseModel):
    monthlyProfit: float
    changePercent: float
