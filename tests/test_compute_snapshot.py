"""compute_snapshot saf fonksiyon testleri (mimari.md Bölüm 7)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.models import Asset, AssetTxType, Transaction, TxType
from app.services import net_worth_service
from app.utils import now_utc

from conftest import make_rates

IST = ZoneInfo("Europe/Istanbul")


async def test_cash_only(db, user):
    now = now_utc()
    db.add_all(
        [
            Transaction(
                user_id=user.id,
                amount=Decimal("500.00"),
                type=TxType.income,
                category="salary",
                date=now - timedelta(days=10),
            ),
            Transaction(
                user_id=user.id,
                amount=Decimal("200.00"),
                type=TxType.expense,
                category="food",
                date=now - timedelta(days=5),
            ),
        ]
    )
    await db.commit()

    values = await net_worth_service.compute_snapshot(db, user.id, now, make_rates())
    assert values.cash_try == Decimal("1300.00")  # 1000 açılış + 500 − 200
    assert values.assets_try == Decimal("0.00")
    assert values.net_worth_try == Decimal("1300.00")


async def test_assets_only(db, user):
    now = now_utc()
    db.add(
        Asset(
            user_id=user.id,
            type="gold",
            quantity=Decimal("2"),
            buy_price=Decimal("3000.00"),
            transaction_type=AssetTxType.buy,
            date=now - timedelta(days=30),
        )
    )
    await db.commit()

    values = await net_worth_service.compute_snapshot(db, user.id, now, make_rates(gold="4000"))
    assert values.assets_try == Decimal("8000.00")  # 2 gram × 4000 (piyasa fiyatı)
    assert values.cash_try == Decimal("1000.00")  # sadece açılış bakiyesi


async def test_mixed(db, user):
    now = now_utc()
    db.add(
        Transaction(
            user_id=user.id,
            amount=Decimal("2000.00"),
            type=TxType.income,
            category="salary",
            date=now - timedelta(days=15),
        )
    )
    db.add(
        Asset(
            user_id=user.id,
            type="usd",
            quantity=Decimal("100"),
            buy_price=Decimal("38.00"),
            transaction_type=AssetTxType.buy,
            date=now - timedelta(days=20),
        )
    )
    await db.commit()

    values = await net_worth_service.compute_snapshot(db, user.id, now, make_rates(usd="40"))
    assert values.cash_try == Decimal("3000.00")
    assert values.assets_try == Decimal("4000.00")  # 100 USD × 40
    assert values.net_worth_try == Decimal("7000.00")


async def test_zero_balance(db, user):
    user.opening_balance = Decimal("0")
    await db.commit()
    values = await net_worth_service.compute_snapshot(db, user.id, now_utc(), make_rates())
    assert values.net_worth_try == Decimal("0.00")


async def test_month_boundary_istanbul(db, user):
    """31 Temmuz 23:59 Europe/Istanbul işlemi Temmuz'a, 1 Ağustos 00:01 Ağustos'a düşmeli."""
    today_local = now_utc().astimezone(IST)
    # Geçen ay (kapanmış ay) üzerinden test edilir.
    y, m = net_worth_service._shift_month(today_local.year, today_local.month, -1)
    last_day = net_worth_service._month_last_day(y, m)
    ny, nm = net_worth_service._shift_month(y, m, 1)

    in_month = datetime(last_day.year, last_day.month, last_day.day, 23, 59, tzinfo=IST)
    next_month = datetime(ny, nm, 1, 0, 1, tzinfo=IST)

    db.add_all(
        [
            Transaction(
                user_id=user.id,
                amount=Decimal("100.00"),
                type=TxType.income,
                category="a",
                date=in_month.astimezone(timezone.utc),
            ),
            Transaction(
                user_id=user.id,
                amount=Decimal("200.00"),
                type=TxType.income,
                category="b",
                date=next_month.astimezone(timezone.utc),
            ),
        ]
    )
    await db.commit()

    as_of = net_worth_service._month_end_moment_utc(y, m)
    values = await net_worth_service.compute_snapshot(db, user.id, as_of, make_rates())
    assert values.cash_try == Decimal("1100.00")  # 1000 + 100; 200 sonraki aya ait
