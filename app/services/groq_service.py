"""Groq proxy + günlük AI içgörü cache (backend.md Bölüm 12)."""
from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import AiInsight, Transaction
from ..utils import month_start, now_utc

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
_ALLOWED_TYPES = {"warning", "suggestion", "positive", "trend"}

_SYSTEM_PROMPT = (
    "Sen deneyimli bir Türk kişisel finans analistisin. Kullanıcının son aylardaki "
    "gelir, gider ve kategori verilerini incele. Kısa, net ve uygulanabilir içgörüler üret. "
    "SADECE geçerli bir JSON dizisi döndür; markdown, açıklama veya kod bloğu kullanma. "
    "Her eleman şu alanlara sahip olmalı: "
    '"type" (yalnızca "warning" | "suggestion" | "positive" | "trend"), '
    '"title" (kısa başlık), "body" (1-2 cümle açıklama). '
    "Tüm metinler Türkçe olmalı. En fazla 4 içgörü üret."
)


def today_key(tz_name: str) -> str:
    return now_utc().astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d")


async def _get_cached(
    db: AsyncSession, user_id: uuid.UUID, date_key: str, kind: str = "spending"
):
    stmt = select(AiInsight).where(
        AiInsight.user_id == user_id,
        AiInsight.kind == kind,
        AiInsight.date_key == date_key,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_today_insights(db: AsyncSession, user_id: uuid.UUID) -> dict:
    date_key = today_key(settings.default_timezone)
    row = await _get_cached(db, user_id, date_key)
    if row is None:
        return {"fromCache": False, "dateKey": date_key, "insights": []}
    return {"fromCache": True, "dateKey": date_key, "insights": row.insights}


async def _aggregate(db: AsyncSession, user_id: uuid.UUID) -> dict:
    # Son 3 ay: bu ayın 2 ay öncesinin 1'i.
    start = month_start(settings.default_timezone, -2)
    stmt = select(Transaction).where(
        Transaction.user_id == user_id, Transaction.date >= start
    )
    txs = list((await db.execute(stmt)).scalars().all())

    monthly: dict[str, dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    category_totals: dict[str, float] = defaultdict(float)
    tz = ZoneInfo(settings.default_timezone)
    for t in txs:
        month_label = t.date.astimezone(tz).strftime("%Y-%m")
        amount = float(t.amount)
        type_val = t.type.value if hasattr(t.type, "value") else t.type
        monthly[month_label][type_val] += amount
        if type_val == "expense":
            category_totals[t.category] += amount

    return {
        "monthly": {k: v for k, v in monthly.items()},
        "categoryTotals": {k: v for k, v in category_totals.items()},
        "transactionCount": len(txs),
    }


def _parse_insights(content: str) -> list[dict]:
    text = content.strip()
    # ```json ... ``` temizle
    if text.startswith("```"):
        text = text.strip("`")
        if text.lstrip().lower().startswith("json"):
            text = text.lstrip()[4:]
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        t = item.get("type", "suggestion")
        if t not in _ALLOWED_TYPES:
            t = "suggestion"
        out.append(
            {
                "type": t,
                "title": str(item.get("title", "")),
                "body": str(item.get("body", "")),
            }
        )
    return out


async def _call_groq(agg: dict) -> list[dict]:
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY tanımlı değil")

    user_content = (
        "Aşağıdaki finansal özet verisine göre içgörüler üret:\n"
        + json.dumps(agg, ensure_ascii=False)
    )
    payload = {
        "model": settings.groq_model,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }
    headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(GROQ_URL, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    content = data["choices"][0]["message"]["content"]
    return _parse_insights(content)


async def analyze(db: AsyncSession, user_id: uuid.UUID) -> dict:
    date_key = today_key(settings.default_timezone)

    # 1) Cache varsa dön.
    cached = await _get_cached(db, user_id, date_key)
    if cached is not None:
        return {"fromCache": True, "dateKey": date_key, "insights": cached.insights}

    # 2-4) Son 3 ayı topla.
    agg = await _aggregate(db, user_id)

    # 3) İşlem yoksa boş dön, API'ye gitme.
    if agg["transactionCount"] == 0:
        return {"fromCache": False, "dateKey": date_key, "insights": []}

    # 5-6) Groq çağrısı + parse.
    insights = await _call_groq(agg)

    # 7) Kaydet.
    row = AiInsight(user_id=user_id, kind="spending", date_key=date_key, insights=insights)
    db.add(row)
    await db.commit()

    return {"fromCache": False, "dateKey": date_key, "insights": insights}


# ─── Alım gücü karnesi yorumu (mimari.md Bölüm 4.6) ──────────────────────────
# Cache anahtarı günlük değil AYLIK (date_key = month_key); ay içinde tek analiz.
# Prompt girdisi ham işlem listesi değil, snapshot serisi + breakdown.

_NET_WORTH_SYSTEM_PROMPT = (
    "Sen deneyimli bir Türk kişisel finans analistisin. Kullanıcının aylık net değer "
    "serisini (TL / USD / gram altın) ve nakit-varlık dağılımını incele. "
    "SADECE geçerli bir JSON nesnesi döndür; markdown, açıklama veya kod bloğu kullanma. "
    'Şu üç alanı doldur: "try", "usd", "gold" — her biri o birim cinsinden alım gücünün '
    "nasıl değiştiğini anlatan 1-2 cümlelik Türkçe bir metin. "
    "Dil suçlayıcı değil açıklayıcı olmalı; kötü gidişatı kura/piyasaya bağlayarak açıkla, "
    'kullanıcıyı suçlama ("kötü yönettin" değil "kur böyle hareket etti").'
)


def _parse_net_worth_insight(content: str) -> dict | None:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lstrip().lower().startswith("json"):
            text = text.lstrip()[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    out = {k: str(data[k]) for k in ("try", "usd", "gold") if data.get(k)}
    return out or None


async def get_net_worth_insight(
    db: AsyncSession, user_id: uuid.UUID, month_key: str, series: list, breakdown: dict
) -> dict | None:
    """Aylık net değer yorumu. Groq erişilemezse None döner — kart yine de çalışır."""
    cached = await _get_cached(db, user_id, month_key, kind="net_worth")
    if cached is not None:
        texts = cached.insights if isinstance(cached.insights, dict) else None
        if not texts:
            return None
        return {
            "text": texts.get("try"),
            "texts": texts,
            "generatedAt": cached.generated_at,
            "fromCache": True,
        }

    if not settings.groq_api_key:
        return None

    user_content = (
        "Aylık net değer serisi ve bu ayın nakit/varlık dağılımı:\n"
        + json.dumps({"series": series, "breakdown": breakdown}, ensure_ascii=False)
    )
    payload = {
        "model": settings.groq_model,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": _NET_WORTH_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }
    headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(GROQ_URL, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        texts = _parse_net_worth_insight(data["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return None
    if texts is None:
        return None

    row = AiInsight(user_id=user_id, kind="net_worth", date_key=month_key, insights=texts)
    db.add(row)
    await db.commit()

    return {
        "text": texts.get("try"),
        "texts": texts,
        "generatedAt": row.generated_at,
        "fromCache": False,
    }
