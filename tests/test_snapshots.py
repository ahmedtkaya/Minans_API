"""ensure_snapshots / build_report / backfill testleri (mimari.md Bölüm 7)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.errors import AppError
from app.models import NetWorthSnapshot, Transaction, TxType
from app.services import net_worth_service
from app.utils import now_utc

from conftest import make_rates


@pytest.fixture
def fixed_rates(monkeypatch):
    async def fake_get_rates_for_date(db, day):
        return make_rates(day)

    monkeypatch.setattr(
        net_worth_service.market_service, "get_rates_for_date", fake_get_rates_for_date
    )


async def _add_income(db, user, days_ago: int, amount: str):
    db.add(
        Transaction(
            user_id=user.id,
            amount=Decimal(amount),
            type=TxType.income,
            category="salary",
            date=now_utc() - timedelta(days=days_ago),
        )
    )
    await db.commit()


async def _snapshots(db, user_id):
    return (
        (
            await db.execute(
                select(NetWorthSnapshot)
                .where(NetWorthSnapshot.user_id == user_id)
                .order_by(NetWorthSnapshot.month_key.asc())
            )
        )
        .scalars()
        .all()
    )


async def test_ensure_snapshots_idempotent(db, user, fixed_rates):
    await _add_income(db, user, 70, "500.00")

    await net_worth_service.ensure_snapshots(db, user.id)
    first = await _snapshots(db, user.id)
    assert len(first) >= 2  # en az iki kapanmış ay
    assert all(s.is_final for s in first)

    await net_worth_service.ensure_snapshots(db, user.id)
    second = await _snapshots(db, user.id)
    assert len(second) == len(first)  # iki kez çağır, snapshot sayısı değişmemeli


async def test_final_snapshot_never_overwritten(db, user, fixed_rates):
    await _add_income(db, user, 70, "500.00")
    await net_worth_service.ensure_snapshots(db, user.id)

    snap = (await _snapshots(db, user.id))[0]
    original = Decimal(snap.net_worth_try)
    snap.net_worth_try = Decimal("999.00")
    await db.commit()

    # Yeni bir eski işlem eklense bile dondurulmuş ay yeniden hesaplanmaz.
    await _add_income(db, user, 80, "12345.00")
    await net_worth_service.ensure_snapshots(db, user.id)

    snap_after = (await _snapshots(db, user.id))[0]
    assert Decimal(snap_after.net_worth_try) == Decimal("999.00")
    assert Decimal(snap_after.net_worth_try) != original or original == Decimal("999.00")


async def test_build_report_structure(db, user, fixed_rates):
    await _add_income(db, user, 70, "500.00")

    report = await net_worth_service.build_report(db, user.id, months=6)
    now_local_key = net_worth_service._month_key(
        now_utc().astimezone(net_worth_service._tz()).year,
        now_utc().astimezone(net_worth_service._tz()).month,
    )
    assert report["currentMonth"] == now_local_key
    assert set(report["units"].keys()) == {"try", "usd", "gold"}
    assert report["units"]["try"]["symbol"] == "₺"
    assert report["breakdown"]["cashTry"] == 1500.0  # 1000 açılış + 500
    assert report["series"][-1]["monthKey"] == now_local_key
    # USD karşılığı türetilir: 1500 / 40
    assert report["units"]["usd"]["value"] == 37.5
    # Canlı ay is_final=False kalmalı
    current = [s for s in await _snapshots(db, user.id) if s.month_key == now_local_key][0]
    assert current.is_final is False
    assert current.source == "live"


async def test_report_requires_opening_balance(db, user, fixed_rates):
    user.opening_balance_date = None
    await db.commit()
    with pytest.raises(AppError) as exc:
        await net_worth_service.build_report(db, user.id)
    assert exc.value.code == "OPENING_BALANCE_REQUIRED"


async def test_user_isolation(db, user, other_user, fixed_rates):
    await _add_income(db, user, 70, "500.00")
    await net_worth_service.ensure_snapshots(db, user.id)

    mine = await _snapshots(db, user.id)
    theirs = await _snapshots(db, other_user.id)
    assert len(mine) >= 1
    assert theirs == []  # B kullanıcısının snapshot'ı A'ya görünmez (ve tersi)


async def test_backfill_idempotent(db, user, fixed_rates):
    await _add_income(db, user, 70, "500.00")

    r1 = await net_worth_service.run_backfill(db, user.id)
    assert r1 == {"status": "completed", "alreadyBackfilled": False}
    count1 = len(await _snapshots(db, user.id))

    r2 = await net_worth_service.run_backfill(db, user.id)
    assert r2 == {"status": "completed", "alreadyBackfilled": True}
    assert len(await _snapshots(db, user.id)) == count1


async def test_backfill_without_history(db, user, fixed_rates):
    user.opening_balance_date = None
    await db.commit()
    with pytest.raises(AppError) as exc:
        await net_worth_service.run_backfill(db, user.id)
    assert exc.value.code == "NOT_ENOUGH_HISTORY"


async def test_opening_balance_reset_clears_snapshots(db, user, fixed_rates):
    await _add_income(db, user, 70, "500.00")
    await net_worth_service.run_backfill(db, user.id)
    assert len(await _snapshots(db, user.id)) >= 1

    await net_worth_service.reset_snapshots(db, user.id)
    await db.commit()
    assert await _snapshots(db, user.id) == []
    refreshed = await db.get(type(user), user.id)
    await db.refresh(refreshed)
    assert refreshed.net_worth_backfilled_at is None
