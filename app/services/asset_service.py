"""Varlık iş mantığı: FIFO satış + otomatik gelir işlemi (backend.md Bölüm 9)."""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..errors import AppError
from ..models import Asset, AssetTxType, Transaction, TxType
from ..utils import month_start, now_utc, to_utc


async def sell_asset(
    db: AsyncSession, user_id: uuid.UUID, asset_type: str, sell_quantity: float, sell_price: float
) -> dict:
    """FIFO satış — tümü tek DB transaction içinde atomik."""
    sell_qty = Decimal(str(sell_quantity))
    sell_prc = Decimal(str(sell_price))

    # 1) İlgili type için 'buy' kayıtlarını tarihe göre artan (FIFO) çek.
    stmt = (
        select(Asset)
        .where(Asset.user_id == user_id)
        .where(Asset.type == asset_type)
        .where(Asset.transaction_type == AssetTxType.buy)
        .order_by(Asset.date.asc(), Asset.created_at.asc())
        .with_for_update()
    )
    buys = list((await db.execute(stmt)).scalars().all())

    # 2) Alış kaydı yoksa hata.
    if not buys:
        raise AppError(400, "asset-not-found", "Satılacak varlık bulunamadı")

    # 3) Yeterli miktar kontrolü.
    total_owned = sum((b.quantity for b in buys), Decimal(0))
    if sell_qty > total_owned:
        raise AppError(400, "insufficient-quantity", f"Yetersiz miktar. Mevcut: {float(total_owned)}")

    # 4) FIFO ile düş.
    remaining = sell_qty
    for buy in buys:
        if remaining <= 0:
            break
        if buy.quantity <= remaining:
            remaining -= buy.quantity
            await db.delete(buy)
        else:
            buy.quantity = buy.quantity - remaining
            remaining = Decimal(0)

    now = now_utc()

    # 5) Yeni 'sell' kaydı.
    sell_row = Asset(
        user_id=user_id,
        type=asset_type,
        quantity=sell_qty,
        buy_price=sell_prc,
        transaction_type=AssetTxType.sell,
        date=now,
    )
    db.add(sell_row)

    # 6) Otomatik gelir işlemi.
    income = Transaction(
        user_id=user_id,
        amount=sell_qty * sell_prc,
        type=TxType.income,
        category="asset_sale",
        note=f"Varlık satışı ({asset_type})",
        card_id=None,
        date=now,
    )
    db.add(income)

    # 7) Commit (tek transaction).
    await db.commit()

    return {
        "soldQuantity": float(sell_qty),
        "soldPrice": float(sell_prc),
        "incomeTransactionId": str(income.id),
    }


async def get_total_value(db: AsyncSession, user_id: uuid.UUID) -> float:
    """SUM(quantity * buy_price) — tüm hareketler (satışlar dahil, istemci ile birebir)."""
    stmt = select(Asset.quantity, Asset.buy_price).where(Asset.user_id == user_id)
    total = 0.0
    for qty, price in (await db.execute(stmt)).all():
        total += float(qty) * float(price)
    return total


async def get_monthly_stats(db: AsyncSession, user_id: uuid.UUID) -> dict:
    tz = settings.default_timezone
    this_start = month_start(tz, 0)
    next_start = month_start(tz, 1)

    stmt = select(Asset.quantity, Asset.buy_price, Asset.transaction_type, Asset.date).where(
        Asset.user_id == user_id
    )
    rows = (await db.execute(stmt)).all()

    this_month_net = 0.0
    prev_total = 0.0
    for qty, price, tx_type, date in rows:
        date = to_utc(date)
        value = float(qty) * float(price)
        is_buy = tx_type == AssetTxType.buy or tx_type == "buy"
        if this_start <= date < next_start:
            this_month_net += value if is_buy else -value
        elif date < this_start and is_buy:
            prev_total += value

    change_percent = (this_month_net / prev_total) * 100.0 if prev_total > 0 else 0.0
    return {"monthlyProfit": this_month_net, "changePercent": change_percent}
