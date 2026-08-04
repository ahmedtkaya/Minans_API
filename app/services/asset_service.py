"""Varlık iş mantığı: FIFO satış + otomatik gelir/gider işlemi.

mimari.md Bölüm 2.2 kararları:
- Alım bir `asset_purchase` **gider** işlemi yaratır (nakit azalır, varlık artar,
  net değer sabit kalır). Satış zaten `asset_sale` gelir işlemi yaratıyordu.
- FIFO satış alış (lot) satırlarını silmez/azaltmaz; düşülen miktar
  `asset_lot_sales` defterine yazılır. Bir lotun kalan miktarı:
  `lot.quantity − Σ(o lotun satışları)`. Böylece "3 ay önce kaç gram vardı"
  sorusu cevaplanabilir ve backfill mümkün olur.

İstemciye dönen görünüm değişmez: listede alış lotları kalan miktarlarıyla
görünür, tükenen lotlar gizlenir.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..errors import AppError
from ..models import Asset, AssetLotSale, AssetTxType, Transaction, TxType
from ..utils import month_start, now_utc, to_utc

ASSET_PURCHASE_CATEGORY = "asset_purchase"
ASSET_SALE_CATEGORY = "asset_sale"


async def _sold_by_lot(db: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, Decimal]:
    """asset_id → o lottan bugüne kadar satılmış toplam miktar."""
    stmt = (
        select(AssetLotSale.asset_id, func.coalesce(func.sum(AssetLotSale.amount), 0))
        .where(AssetLotSale.user_id == user_id)
        .group_by(AssetLotSale.asset_id)
    )
    return {row[0]: Decimal(row[1]) for row in (await db.execute(stmt)).all()}


def _remaining(asset: Asset, sold_map: dict[uuid.UUID, Decimal]) -> Decimal:
    return Decimal(asset.quantity) - sold_map.get(asset.id, Decimal(0))


async def create_asset(
    db: AsyncSession, user_id: uuid.UUID, asset_type: str, quantity, buy_price, date
) -> Asset:
    """Alış lotu + otomatik `asset_purchase` gider işlemi (tek transaction)."""
    qty = Decimal(str(quantity))
    price = Decimal(str(buy_price))
    when = to_utc(date)

    asset = Asset(
        user_id=user_id,
        type=asset_type,
        quantity=qty,
        buy_price=price,
        transaction_type=AssetTxType.buy,
        date=when,
    )
    db.add(asset)

    expense = Transaction(
        user_id=user_id,
        amount=qty * price,
        type=TxType.expense,
        category=ASSET_PURCHASE_CATEGORY,
        note=f"Varlık alımı ({asset_type})",
        card_id=None,
        date=when,
    )
    db.add(expense)

    await db.commit()
    await db.refresh(asset)
    return asset


async def sell_asset(
    db: AsyncSession, user_id: uuid.UUID, asset_type: str, sell_quantity: float, sell_price: float
) -> dict:
    """FIFO satış — tümü tek DB transaction içinde atomik."""
    sell_qty = Decimal(str(sell_quantity))
    sell_prc = Decimal(str(sell_price))

    # 1) İlgili type için 'buy' lotlarını tarihe göre artan (FIFO) çek ve kilitle.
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

    # 3) Yeterli miktar kontrolü (lot defterindeki satışlar düşülmüş haliyle).
    sold_map = await _sold_by_lot(db, user_id)
    remaining_by_lot = {b.id: _remaining(b, sold_map) for b in buys}
    total_owned = sum(remaining_by_lot.values(), Decimal(0))
    if sell_qty > total_owned:
        raise AppError(400, "insufficient-quantity", f"Yetersiz miktar. Mevcut: {float(total_owned)}")

    now = now_utc()

    # 4) Otomatik gelir işlemi (lot satırlarına bağlanacağı için önce flush edilir).
    income = Transaction(
        user_id=user_id,
        amount=sell_qty * sell_prc,
        type=TxType.income,
        category=ASSET_SALE_CATEGORY,
        note=f"Varlık satışı ({asset_type})",
        card_id=None,
        date=now,
    )
    db.add(income)
    await db.flush()

    # 5) FIFO ile düş — lotlar yerinde değişmez, tüketim deftere yazılır.
    remaining = sell_qty
    for buy in buys:
        if remaining <= 0:
            break
        available = remaining_by_lot[buy.id]
        if available <= 0:
            continue
        take = available if available <= remaining else remaining
        db.add(
            AssetLotSale(
                user_id=user_id,
                asset_id=buy.id,
                amount=take,
                unit_price=sell_prc,
                sold_at=now,
                transaction_id=income.id,
            )
        )
        remaining -= take

    # 6) Yeni 'sell' kaydı (istemci listesi için hareket kaydı).
    sell_row = Asset(
        user_id=user_id,
        type=asset_type,
        quantity=sell_qty,
        buy_price=sell_prc,
        transaction_type=AssetTxType.sell,
        date=now,
    )
    db.add(sell_row)

    # 7) Commit (tek transaction).
    await db.commit()

    return {
        "soldQuantity": float(sell_qty),
        "soldPrice": float(sell_prc),
        "incomeTransactionId": str(income.id),
    }


async def list_assets_view(db: AsyncSession, user_id: uuid.UUID) -> list[dict]:
    """İstemci görünümü: alış lotları kalan miktarıyla (tükenenler gizli) + satışlar."""
    from ..serializers import asset_out

    stmt = select(Asset).where(Asset.user_id == user_id).order_by(Asset.date.desc())
    rows = list((await db.execute(stmt)).scalars().all())
    sold_map = await _sold_by_lot(db, user_id)

    out: list[dict] = []
    for a in rows:
        payload = asset_out(a)
        if a.transaction_type == AssetTxType.buy or a.transaction_type == "buy":
            rem = _remaining(a, sold_map)
            if rem <= 0:
                continue
            payload["quantity"] = float(rem)
        out.append(payload)
    return out


async def get_total_value(db: AsyncSession, user_id: uuid.UUID) -> float:
    """Alış lotlarının kalanı × alış fiyatı + satış hareketleri (istemci ile birebir)."""
    stmt = select(Asset).where(Asset.user_id == user_id)
    rows = list((await db.execute(stmt)).scalars().all())
    sold_map = await _sold_by_lot(db, user_id)

    total = Decimal(0)
    for a in rows:
        is_buy = a.transaction_type == AssetTxType.buy or a.transaction_type == "buy"
        qty = _remaining(a, sold_map) if is_buy else Decimal(a.quantity)
        if qty > 0:
            total += qty * Decimal(a.buy_price)
    return float(total)


async def get_monthly_stats(db: AsyncSession, user_id: uuid.UUID) -> dict:
    tz = settings.default_timezone
    this_start = month_start(tz, 0)
    next_start = month_start(tz, 1)

    stmt = select(Asset).where(Asset.user_id == user_id)
    rows = list((await db.execute(stmt)).scalars().all())
    sold_map = await _sold_by_lot(db, user_id)

    this_month_net = 0.0
    prev_total = 0.0
    for a in rows:
        date = to_utc(a.date)
        is_buy = a.transaction_type == AssetTxType.buy or a.transaction_type == "buy"
        qty = _remaining(a, sold_map) if is_buy else Decimal(a.quantity)
        value = float(qty) * float(a.buy_price)
        if this_start <= date < next_start:
            this_month_net += value if is_buy else -value
        elif date < this_start and is_buy:
            prev_total += value

    change_percent = (this_month_net / prev_total) * 100.0 if prev_total > 0 else 0.0
    return {"monthlyProfit": this_month_net, "changePercent": change_percent}
