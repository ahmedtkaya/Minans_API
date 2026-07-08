"""Piyasa fiyatları proxy'si + 15 dk cache (backend.md Bölüm 13)."""
from __future__ import annotations

import time

import httpx

from ..errors import AppError

PRIMARY_URL = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.min.json"
FALLBACK_URL = "https://latest.currency-api.pages.dev/v1/currencies/usd.min.json"
_TROY_OUNCE_GRAMS = 31.1035
_CACHE_TTL_SECONDS = 15 * 60

_cache: dict = {"data": None, "ts": 0.0}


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


async def fetch_prices() -> dict:
    now = time.time()
    if _cache["data"] is not None and (now - _cache["ts"]) < _CACHE_TTL_SECONDS:
        return _cache["data"]

    data = await _fetch_json()
    rates = data.get("usd", {})
    try:
        usd_try = float(rates["try"])
        eur_try = usd_try / float(rates["eur"])
        gold_try = (usd_try / float(rates["xau"])) / _TROY_OUNCE_GRAMS
    except (KeyError, ZeroDivisionError, TypeError, ValueError):
        raise AppError(502, "market-unavailable", "Piyasa fiyatları alınamadı.")

    result = {"usdTry": usd_try, "eurTry": eur_try, "goldTry": gold_try}
    _cache["data"] = result
    _cache["ts"] = now
    return result
