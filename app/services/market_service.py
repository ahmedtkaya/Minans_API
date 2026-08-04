"""Piyasa fiyatları proxy'si + 15 dk cache + tarihsel kur çekimi (mimari.md Bölüm 4.2).

Altın gram dönüşümü tek yerde: fawazahmed0 API'si `xau` değerini troy ons
üzerinden verir; `goldGramTry = xauTry / GOLD_GRAMS_PER_TROY_OUNCE`.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import AppError
from ..models import MarketRateHistory

PRIMARY_URL = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.min.json"
FALLBACK_URL = "https://latest.currency-api.pages.dev/v1/currencies/usd.min.json"

# Tarihsel uçlar (CDN birincil, Cloudflare yedek) — {d} = YYYY-MM-DD.
HISTORICAL_PRIMARY = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{d}/v1/currencies/try.json"
HISTORICAL_FALLBACK = "https://{d}.currency-api.pages.dev/v1/currencies/try.json"

GOLD_GRAMS_PER_TROY_OUNCE = Decimal("31.1034768")

_HIST_TIMEOUT_SECONDS = 5.0
_HIST_ATTEMPTS = 2
_MAX_LOOKBACK_DAYS = 7  # hafta sonu/tatil için en yakın önceki iş günü araması

_CACHE_TTL_SECONDS = 15 * 60
_cache: dict = {"data": None, "ts": 0.0}


class MarketDataUnavailable(AppError):
    def __init__(self, message: str = "Piyasa verisi alınamadı."):
        super().__init__(502, "MARKET_DATA_UNAVAILABLE", message)


@dataclass(frozen=True)
class RateSet:
    rate_date: date
    usd_try: Decimal
    eur_try: Decimal
    gold_gram_try: Decimal
    estimated: bool = False  # istenen günün verisi yok, en yakın kur kullanıldı


async def _fetch_json() -> dict:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        for url in (PRIMARY_URL, FALLBACK_URL):
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                return resp.json()
            except (httpx.HTTPError, ValueError):
                continue
    raise AppError(502, "market-unavailable", "Piyasa fiyatları alınamadı.")


async def fetch_prices(db: AsyncSession | None = None) -> dict:
    """Bugünün kurları (15 dk bellek cache'i). db verilirse market_rate_history'ye de yazar."""
    now = time.time()
    if _cache["data"] is not None and (now - _cache["ts"]) < _CACHE_TTL_SECONDS:
        return _cache["data"]

    data = await _fetch_json()
    rates = data.get("usd", {})
    try:
        usd_try = float(rates["try"])
        eur_try = usd_try / float(rates["eur"])
        gold_try = (usd_try / float(rates["xau"])) / float(GOLD_GRAMS_PER_TROY_OUNCE)
    except (KeyError, ZeroDivisionError, TypeError, ValueError):
        raise AppError(502, "market-unavailable", "Piyasa fiyatları alınamadı.")

    result = {"usdTry": usd_try, "eurTry": eur_try, "goldTry": gold_try}
    _cache["data"] = result
    _cache["ts"] = now

    if db is not None:
        await _store_rates(
            db,
            date.today(),
            RateSet(
                rate_date=date.today(),
                usd_try=Decimal(str(usd_try)),
                eur_try=Decimal(str(eur_try)),
                gold_gram_try=Decimal(str(gold_try)),
            ),
        )
    return result


async def _store_rates(db: AsyncSession, day: date, rates: RateSet) -> None:
    existing = await db.get(MarketRateHistory, day)
    if existing is None:
        db.add(
            MarketRateHistory(
                rate_date=day,
                usd_try=rates.usd_try,
                eur_try=rates.eur_try,
                gold_gram_try=rates.gold_gram_try,
            )
        )
        await db.commit()


async def _fetch_historical_day(client: httpx.AsyncClient, day: date) -> dict | None:
    """Tek günün try.json verisi; veri yoksa None (404 vb.)."""
    d = day.isoformat()
    for url in (HISTORICAL_PRIMARY.format(d=d), HISTORICAL_FALLBACK.format(d=d)):
        for attempt in range(_HIST_ATTEMPTS):
            try:
                resp = await client.get(url)
                if resp.status_code == 404:
                    return None  # o gün için veri yayınlanmamış
                resp.raise_for_status()
                return resp.json()
            except (httpx.HTTPError, ValueError):
                if attempt < _HIST_ATTEMPTS - 1:
                    await asyncio.sleep(0.5 * (2**attempt))  # exponential backoff
    return None


def _parse_try_rates(data: dict, day: date, estimated: bool) -> RateSet | None:
    rates = data.get("try", {})
    try:
        usd_try = Decimal(1) / Decimal(str(rates["usd"]))
        eur_try = Decimal(1) / Decimal(str(rates["eur"]))
        xau_try = Decimal(1) / Decimal(str(rates["xau"]))
        gold_gram_try = xau_try / GOLD_GRAMS_PER_TROY_OUNCE
    except (KeyError, ZeroDivisionError, TypeError, ValueError, ArithmeticError):
        return None
    return RateSet(
        rate_date=day,
        usd_try=usd_try,
        eur_try=eur_try,
        gold_gram_try=gold_gram_try,
        estimated=estimated,
    )


async def get_rates_for_date(db: AsyncSession, day: date) -> RateSet:
    """Önce market_rate_history, yoksa dış API + kaydet.

    Hafta sonu/tatilde en yakın önceki iş günü kullanılır (en fazla 7 gün
    geriye); hiç bulunamazsa MarketDataUnavailable fırlatılır.
    """
    row = await db.get(MarketRateHistory, day)
    if row is not None:
        return RateSet(
            rate_date=day,
            usd_try=Decimal(row.usd_try),
            eur_try=Decimal(row.eur_try),
            gold_gram_try=Decimal(row.gold_gram_try),
        )

    async with httpx.AsyncClient(timeout=_HIST_TIMEOUT_SECONDS, follow_redirects=True) as client:
        for back in range(_MAX_LOOKBACK_DAYS + 1):
            target = day - timedelta(days=back)
            data = await _fetch_historical_day(client, target)
            if data is None:
                continue
            rates = _parse_try_rates(data, day, estimated=back > 0)
            if rates is None:
                continue
            # İstenen günün anahtarıyla saklanır; sonraki bakışlar cache'ten döner.
            await _store_rates(db, day, rates)
            return rates

    raise MarketDataUnavailable(f"{day.isoformat()} için kur verisi bulunamadı.")
