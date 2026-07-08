"""ORM satırlarını istemcinin beklediği camelCase / sayı / tarih sözlüklerine çevirir."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from .models import Asset, Card, Goal, RecurringPayment, Transaction, User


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
    return {
        "id": str(g.id),
        "name": g.name,
        "type": g.type,
        "amount": _f(g.amount),
        "unit": g.unit,
        "buyPrice": _f(g.buy_price),
        "createdAt": g.created_at,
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


def recurring_out(r: RecurringPayment) -> dict:
    return {
        "id": str(r.id),
        "title": r.title,
        "amount": _f(r.amount),
        "type": _enum(r.type),
        "createdAt": r.created_at,
    }
