"""ORM satırlarını istemcinin beklediği camelCase / sayı / tarih sözlüklerine çevirir."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from .models import (
    Asset,
    Card,
    Goal,
    GoalContribution,
    NetWorthSnapshot,
    RecurringPayment,
    Transaction,
    User,
)


def _f(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _enum(value: Any) -> Any:
    return value.value if hasattr(value, "value") else value


def user_out(u: User) -> dict:
    return {
        "id": str(u.id),
        "firstName": u.first_name,
        "lastName": u.last_name,
        "email": u.email,
    }


def transaction_out(t: Transaction) -> dict:
    return {
        "id": str(t.id),
        "amount": _f(t.amount),
        "type": _enum(t.type),
        "category": t.category,
        "note": t.note,
        "cardId": str(t.card_id) if t.card_id else None,
        "date": t.date,
        "createdAt": t.created_at,
    }


def goal_out(g: Goal) -> dict:
    target = _f(g.target_amount) or 0.0
    current = _f(g.current_amount) or 0.0
    progress = round(current / target * 100, 2) if target > 0 else 0.0
    return {
        "id": str(g.id),
        "name": g.name,
        "icon": g.icon,
        "targetAmount": target,
        "currentAmount": current,
        "progress": progress,
        "completed": current >= target,
        "createdAt": g.created_at,
        "updatedAt": g.updated_at,
    }


def goal_contribution_out(c: GoalContribution) -> dict:
    return {
        "id": str(c.id),
        "goalId": str(c.goal_id),
        "amount": _f(c.amount),
        "note": c.note,
        "createdAt": c.created_at,
    }


def asset_out(a: Asset) -> dict:
    return {
        "id": str(a.id),
        "type": a.type,
        "quantity": _f(a.quantity),
        "buyPrice": _f(a.buy_price),
        "transactionType": _enum(a.transaction_type),
        "date": a.date,
    }


def card_out(c: Card) -> dict:
    return {
        "id": str(c.id),
        "lastFourDigits": c.last_four_digits,
        "bank": _enum(c.bank),
        "cardType": _enum(c.card_type),
        "createdAt": c.created_at,
    }


def _derived_units(s: NetWorthSnapshot) -> dict:
    """USD/altın karşılıkları kolonda saklanmaz, kurlardan türetilir (mimari.md 3.2)."""
    net = Decimal(s.net_worth_try)
    return {
        "try": round(float(net), 2),
        "usd": round(float(net / Decimal(s.usd_try)), 2),
        "gold": round(float(net / Decimal(s.gold_gram_try)), 2),
    }


def net_worth_series_item(s: NetWorthSnapshot) -> dict:
    units = _derived_units(s)
    return {
        "monthKey": s.month_key,
        "try": units["try"],
        "usd": units["usd"],
        "gold": units["gold"],
        "rates": {
            "usdTry": _f(s.usd_try),
            "eurTry": _f(s.eur_try),
            "goldGramTry": _f(s.gold_gram_try),
        },
    }


def net_worth_snapshot_out(s: NetWorthSnapshot) -> dict:
    units = _derived_units(s)
    return {
        "id": str(s.id),
        "monthKey": s.month_key,
        "capturedAt": s.captured_at,
        "isFinal": bool(s.is_final),
        "source": s.source,
        "cashTry": _f(s.cash_try),
        "assetsTry": _f(s.assets_try),
        "netWorthTry": _f(s.net_worth_try),
        "netWorthUsd": units["usd"],
        "netWorthGold": units["gold"],
        "rates": {
            "usdTry": _f(s.usd_try),
            "eurTry": _f(s.eur_try),
            "goldGramTry": _f(s.gold_gram_try),
        },
    }


def recurring_out(r: RecurringPayment) -> dict:
    return {
        "id": str(r.id),
        "title": r.title,
        "amount": _f(r.amount),
        "type": _enum(r.type),
        "createdAt": r.created_at,
    }
