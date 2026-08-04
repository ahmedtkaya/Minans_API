"""market_rate_history tablosu (mimari.md Bölüm 3.3) — kullanıcıdan bağımsız kur cache'i.

1.000 kullanıcının backfill'i aynı satırları paylaşır; dış API'ye giden istek
sayısını iki basamak düşürür.
"""
from __future__ import annotations

from sqlalchemy import Column, Date, Numeric

from ..database import Base
from .base import created_ts


class MarketRateHistory(Base):
    __tablename__ = "market_rate_history"

    rate_date = Column(Date, primary_key=True)
    usd_try = Column(Numeric(18, 6), nullable=False)
    eur_try = Column(Numeric(18, 6), nullable=False)
    gold_gram_try = Column(Numeric(18, 6), nullable=False)
    fetched_at = created_ts()
