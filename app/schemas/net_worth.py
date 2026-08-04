"""Alım gücü karnesi şemaları (mimari.md Bölüm 4.5)."""
from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from ..utils import UtcDatetime


class NetWorthUnit(BaseModel):
    value: float
    changePct: Optional[float] = None  # yoksa: karşılaştırma için yeterli geçmiş yok
    changeAbs: Optional[float] = None
    symbol: str


class NetWorthUnits(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    # `try` Python'da anahtar kelime — alias ile serialize edilir.
    try_: NetWorthUnit = Field(alias="try")
    usd: NetWorthUnit
    gold: NetWorthUnit


class NetWorthRates(BaseModel):
    usdTry: float
    eurTry: float
    goldGramTry: float


class NetWorthSeriesItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    monthKey: str
    try_: float = Field(alias="try")
    usd: float
    gold: float
    rates: NetWorthRates


class NetWorthBreakdown(BaseModel):
    cashTry: float
    assetsTry: float


class NetWorthInsight(BaseModel):
    text: Optional[str] = None  # aktif birim için varsayılan (TL) cümle
    texts: Optional[dict[str, str]] = None  # {"try": ..., "usd": ..., "gold": ...}
    generatedAt: Optional[UtcDatetime] = None
    fromCache: bool = False


class NetWorthReport(BaseModel):
    currentMonth: str
    isBackfilled: bool
    units: NetWorthUnits
    breakdown: NetWorthBreakdown
    series: list[NetWorthSeriesItem]
    insight: Optional[NetWorthInsight] = None


class NetWorthSnapshotOut(BaseModel):
    id: str
    monthKey: str
    capturedAt: UtcDatetime
    isFinal: bool
    source: str
    cashTry: float
    assetsTry: float
    netWorthTry: float
    netWorthUsd: float
    netWorthGold: float
    rates: NetWorthRates


class BackfillResponse(BaseModel):
    status: str  # completed | processing
    alreadyBackfilled: Optional[bool] = None


class OpeningBalanceRequest(BaseModel):
    openingBalance: float = Field(ge=-1_000_000_000_000, le=1_000_000_000_000)
    openingBalanceDate: date


class OpeningBalanceResponse(BaseModel):
    openingBalance: float
    openingBalanceDate: Optional[date] = None
