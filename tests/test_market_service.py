"""Tarihsel kur servisi testleri (mimari.md Bölüm 7)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.errors import AppError
from app.models import MarketRateHistory
from app.services import market_service


async def test_cache_hit_skips_network(db, monkeypatch):
    day = date(2026, 6, 30)
    db.add(
        MarketRateHistory(
            rate_date=day,
            usd_try=Decimal("41.5"),
            eur_try=Decimal("44.2"),
            gold_gram_try=Decimal("4150.75"),
        )
    )
    await db.commit()

    async def boom(*args, **kwargs):
        raise AssertionError("cache varken dış API çağrılmamalı")

    monkeypatch.setattr(market_service, "_fetch_historical_day", boom)

    rates = await market_service.get_rates_for_date(db, day)
    assert rates.usd_try == Decimal("41.5")
    assert rates.gold_gram_try == Decimal("4150.75")
    assert rates.estimated is False


async def test_unavailable_raises_typed_error(db, monkeypatch):
    async def no_data(client, day):
        return None

    monkeypatch.setattr(market_service, "_fetch_historical_day", no_data)

    with pytest.raises(AppError) as exc:
        await market_service.get_rates_for_date(db, date(2026, 7, 31))
    assert exc.value.code == "MARKET_DATA_UNAVAILABLE"
    assert exc.value.status_code == 502


async def test_weekend_walks_back_to_previous_business_day(db, monkeypatch):
    requested = date(2026, 7, 26)  # Pazar varsayalım
    available = requested - timedelta(days=2)

    async def only_friday(client, day):
        if day == available:
            # try.json biçimi: 1 TRY'nin karşılıkları
            return {"try": {"usd": 0.025, "eur": 0.02, "xau": 0.0000073}}
        return None

    monkeypatch.setattr(market_service, "_fetch_historical_day", only_friday)

    rates = await market_service.get_rates_for_date(db, requested)
    assert rates.estimated is True  # istenen günün verisi yok, en yakın kur kullanıldı
    assert rates.usd_try == Decimal(1) / Decimal("0.025")  # 40

    # İstenen günün anahtarıyla cache'lendi.
    row = await db.get(MarketRateHistory, requested)
    assert row is not None
    assert Decimal(row.usd_try) == Decimal("40")


async def test_gold_gram_conversion_constant():
    """xau troy ons bazlı gelir; gram dönüşümü tek sabitten yapılır."""
    assert market_service.GOLD_GRAMS_PER_TROY_OUNCE == Decimal("31.1034768")
