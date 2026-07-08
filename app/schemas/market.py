"""Piyasa fiyatı şemaları (backend.md Bölüm 13)."""
from __future__ import annotations

from pydantic import BaseModel


class MarketPrices(BaseModel):
    usdTry: float
    eurTry: float
    goldTry: float
