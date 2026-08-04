"""FIFO + asset_lot_sales defteri testleri (mimari.md Bölüm 2.2 ve 7)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.errors import AppError
from app.models import Asset, AssetLotSale, AssetTxType, Transaction, TxType
from app.services import asset_service, net_worth_service
from app.utils import now_utc

from conftest import make_rates


async def test_purchase_creates_expense_transaction(db, user):
    await asset_service.create_asset(
        db, user.id, "gold", 2, 3000, now_utc() - timedelta(days=1)
    )
    tx = (
        await db.execute(
            select(Transaction).where(
                Transaction.user_id == user.id,
                Transaction.category == asset_service.ASSET_PURCHASE_CATEGORY,
            )
        )
    ).scalar_one()
    assert tx.type == TxType.expense
    assert Decimal(tx.amount) == Decimal("6000.00")


async def test_fifo_writes_ledger_and_keeps_lots_intact(db, user):
    now = now_utc()
    await asset_service.create_asset(db, user.id, "gold", 5, 3000, now - timedelta(days=90))
    await asset_service.create_asset(db, user.id, "gold", 3, 3100, now - timedelta(days=60))

    await asset_service.sell_asset(db, user.id, "gold", 6, 4200)

    # Lotlar yerinde: miktarlar değişmedi, silinmedi.
    lots = (
        (
            await db.execute(
                select(Asset)
                .where(Asset.user_id == user.id, Asset.transaction_type == AssetTxType.buy)
                .order_by(Asset.date.asc())
            )
        )
        .scalars()
        .all()
    )
    assert [Decimal(l.quantity) for l in lots] == [Decimal("5"), Decimal("3")]

    # Defter: ilk lottan 5, ikinciden 1 (FIFO).
    sales = (
        (
            await db.execute(
                select(AssetLotSale)
                .where(AssetLotSale.user_id == user.id)
                .order_by(AssetLotSale.amount.desc())
            )
        )
        .scalars()
        .all()
    )
    assert [Decimal(s.amount) for s in sales] == [Decimal("5"), Decimal("1")]
    assert all(s.transaction_id is not None for s in sales)


async def test_history_reconstruction(db, user):
    """'3 ay önce kaç gram altınım vardı' sorusu cevaplanabilmeli."""
    now = now_utc()
    await asset_service.create_asset(db, user.id, "gold", 5, 3000, now - timedelta(days=90))
    await asset_service.create_asset(db, user.id, "gold", 3, 3100, now - timedelta(days=60))
    await asset_service.sell_asset(db, user.id, "gold", 6, 4200)  # satış: şimdi

    rates = make_rates(gold="4000")
    # Satıştan önce (45 gün önce): 8 gram → 32.000 ₺
    before = await net_worth_service.compute_snapshot(
        db, user.id, now - timedelta(days=45), rates
    )
    assert before.assets_try == Decimal("32000.00")
    # İki alım arası (75 gün önce): 5 gram → 20.000 ₺
    mid = await net_worth_service.compute_snapshot(db, user.id, now - timedelta(days=75), rates)
    assert mid.assets_try == Decimal("20000.00")
    # Bugün: 2 gram → 8.000 ₺
    today = await net_worth_service.compute_snapshot(db, user.id, now_utc(), rates)
    assert today.assets_try == Decimal("8000.00")


async def test_sell_insufficient_quantity(db, user):
    await asset_service.create_asset(db, user.id, "usd", 100, 40, now_utc() - timedelta(days=5))
    with pytest.raises(AppError) as exc:
        await asset_service.sell_asset(db, user.id, "usd", 150, 41)
    assert exc.value.code == "insufficient-quantity"


async def test_sell_twice_respects_ledger(db, user):
    """İkinci satış, defterde düşülmüş kalan miktarı görmeli."""
    await asset_service.create_asset(db, user.id, "usd", 100, 40, now_utc() - timedelta(days=5))
    await asset_service.sell_asset(db, user.id, "usd", 60, 41)
    with pytest.raises(AppError):
        await asset_service.sell_asset(db, user.id, "usd", 50, 41)  # kalan 40 < 50
    await asset_service.sell_asset(db, user.id, "usd", 40, 41)  # kalanın tamamı satılır


async def test_list_view_shows_remaining_and_hides_exhausted(db, user):
    now = now_utc()
    await asset_service.create_asset(db, user.id, "gold", 5, 3000, now - timedelta(days=90))
    await asset_service.create_asset(db, user.id, "gold", 3, 3100, now - timedelta(days=60))
    await asset_service.sell_asset(db, user.id, "gold", 6, 4200)

    view = await asset_service.list_assets_view(db, user.id)
    buys = [v for v in view if v["transactionType"] == "buy"]
    sells = [v for v in view if v["transactionType"] == "sell"]
    assert len(buys) == 1  # tükenen ilk lot gizlendi
    assert buys[0]["quantity"] == 2.0  # 3 − 1
    assert len(sells) == 1
    assert sells[0]["quantity"] == 6.0
