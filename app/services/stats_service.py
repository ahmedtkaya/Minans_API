"""Dashboard/rapor SQL agregasyonları (backend.md Bölüm 7)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import Transaction
from ..utils import month_start, now_utc

_INCOME_CASE = case((Transaction.type == "income", Transaction.amount), else_=-Transaction.amount)


async def get_balance(db: AsyncSession, user_id: uuid.UUID, start: Optional[datetime]) -> float:
    stmt = select(func.coalesce(func.sum(_INCOME_CASE), 0)).where(Transaction.user_id == user_id)
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)
    return float((await db.execute(stmt)).scalar_one())


async def _net_between(db, user_id, start, end) -> float:
    stmt = (
        select(func.coalesce(func.sum(_INCOME_CASE), 0))
        .where(Transaction.user_id == user_id)
        .where(Transaction.date >= start)
        .where(Transaction.date < end)
    )
    return float((await db.execute(stmt)).scalar_one())


async def get_monthly_change_percent(db: AsyncSession, user_id: uuid.UUID) -> float:
    tz = settings.default_timezone
    this_start = month_start(tz, 0)
    next_start = month_start(tz, 1)
    last_start = month_start(tz, -1)

    this_net = await _net_between(db, user_id, this_start, next_start)
    last_net = await _net_between(db, user_id, last_start, this_start)

    if last_net == 0:
        return 0.0
    return ((this_net - last_net) / abs(last_net)) * 100.0


async def get_income_expense(
    db: AsyncSession, user_id: uuid.UUID, start: Optional[datetime]
) -> dict:
    income_sum = func.coalesce(
        func.sum(case((Transaction.type == "income", Transaction.amount), else_=0)), 0
    )
    expense_sum = func.coalesce(
        func.sum(case((Transaction.type == "expense", Transaction.amount), else_=0)), 0
    )
    stmt = select(income_sum, expense_sum).where(Transaction.user_id == user_id)
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)
    row = (await db.execute(stmt)).one()
    return {"income": float(row[0]), "expense": float(row[1])}


async def get_expense_by_category(
    db: AsyncSession, user_id: uuid.UUID, start: Optional[datetime]
) -> dict:
    stmt = (
        select(Transaction.category, func.coalesce(func.sum(Transaction.amount), 0))
        .where(Transaction.user_id == user_id)
        .where(Transaction.type == "expense")
        .group_by(Transaction.category)
    )
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)
    result = {}
    for category, total in (await db.execute(stmt)).all():
        result[category] = float(total)
    return result


async def get_expense_by_card(
    db: AsyncSession, user_id: uuid.UUID, start: Optional[datetime]
) -> dict:
    stmt = (
        select(Transaction.card_id, func.coalesce(func.sum(Transaction.amount), 0))
        .where(Transaction.user_id == user_id)
        .where(Transaction.type == "expense")
        .group_by(Transaction.card_id)
    )
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)
    result: dict[str, float] = {}
    for card_id, total in (await db.execute(stmt)).all():
        key = str(card_id) if card_id else "cash"
        result[key] = result.get(key, 0.0) + float(total)
    return result


async def get_total_expense(
    db: AsyncSession, user_id: uuid.UUID, start: Optional[datetime]
) -> float:
    stmt = (
        select(func.coalesce(func.sum(Transaction.amount), 0))
        .where(Transaction.user_id == user_id)
        .where(Transaction.type == "expense")
    )
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)
    return float((await db.execute(stmt)).scalar_one())


async def get_expense_trend(
    db: AsyncSession, user_id: uuid.UUID, start: Optional[datetime]
) -> list[float]:
    """4 elemanlı kova dizisi. diff<=7 -> 3, <=14 -> 2, <=21 -> 1, aksi 0."""
    stmt = (
        select(Transaction.date, Transaction.amount)
        .where(Transaction.user_id == user_id)
        .where(Transaction.type == "expense")
    )
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)

    buckets = [0.0, 0.0, 0.0, 0.0]
    now = now_utc()
    for date, amount in (await db.execute(stmt)).all():
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        diff_days = (now - date).total_seconds() / 86400.0
        if diff_days <= 7:
            idx = 3
        elif diff_days <= 14:
            idx = 2
        elif diff_days <= 21:
            idx = 1
        else:
            idx = 0
        buckets[idx] += float(amount)
    return buckets
