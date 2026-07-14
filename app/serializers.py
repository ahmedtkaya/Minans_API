"""ORM satırlarını istemcinin beklediği camelCase / sayı / tarih sözlüklerine çevirir."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from .models import Asset, Card, Goal, GoalContribution, RecurringPayment, Transaction, User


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


def recurring_out(r: RecurringPayment) -> dict:
    return {
        "id": str(r.id),
        "title": r.title,
        "amount": _f(r.amount),
        "type": _enum(r.type),
        "createdAt": r.created_at,
    }
