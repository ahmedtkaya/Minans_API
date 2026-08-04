"""Alım gücü karnesi: snapshot üretimi + rapor derleme (mimari.md Bölüm 4.3).

netWorthTry(t) = cashTry(t) + assetsTry(t)
  cashTry(t)   = openingBalance + Σ(gelir ≤ t) − Σ(gider ≤ t)
  assetsTry(t) = Σ_lot ( kalanMiktar_lot(t) × birimFiyat(lot.assetType, t) )

USD/altın karşılıkları saklanmaz, kurlardan türetilir. Kapanmış aylar
`is_final = true` ile dondurulur; içinde bulunulan ay her istekte canlı
hesaplanır ve üzerine yazılır.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..errors import AppError
from ..models import (
    Asset,
    AssetLotSale,
    AssetTxType,
    NetWorthSnapshot,
    Transaction,
    TxType,
    User,
)
from ..utils import now_utc, to_utc
from . import market_service
from .market_service import RateSet

MAX_BACKFILL_MONTHS = 36

_TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True)
class SnapshotValues:
    cash_try: Decimal
    assets_try: Decimal

    @property
    def net_worth_try(self) -> Decimal:
        return self.cash_try + self.assets_try


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.default_timezone)


def _month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _shift_month(year: int, month: int, offset: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + offset
    y, m = divmod(total, 12)
    return y, m + 1


def _month_start_utc(year: int, month: int) -> datetime:
    """Ay sınırı DEFAULT_TIMEZONE bazında (mimari.md 2.1)."""
    return datetime(year, month, 1, tzinfo=_tz()).astimezone(timezone.utc)


def _month_last_day(year: int, month: int) -> date:
    ny, nm = _shift_month(year, month, 1)
    return date(ny, nm, 1) - timedelta(days=1)


def _month_end_moment_utc(year: int, month: int) -> datetime:
    """Ayın son anı (bir sonraki ayın başlangıcından hemen önce)."""
    ny, nm = _shift_month(year, month, 1)
    return _month_start_utc(ny, nm) - timedelta(microseconds=1)


def _round2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _rate_for_type(asset_type: str, rates: RateSet) -> Decimal | None:
    return {
        "usd": rates.usd_try,
        "eur": rates.eur_try,
        "gold": rates.gold_gram_try,
    }.get(asset_type)


async def _load_events(db: AsyncSession, user_id: uuid.UUID):
    """Tüm geçmiş tek seferde çekilir (ay başına N sorgu değil — mimari.md 4.3)."""
    tx_rows = (
        await db.execute(
            select(Transaction.date, Transaction.type, Transaction.amount).where(
                Transaction.user_id == user_id
            )
        )
    ).all()
    cash_events = sorted(
        (
            (
                to_utc(d),
                Decimal(a) if (t == TxType.income or t == "income") else -Decimal(a),
            )
            for d, t, a in tx_rows
        ),
        key=lambda e: e[0],
    )

    buy_rows = (
        await db.execute(
            select(Asset.date, Asset.type, Asset.quantity, Asset.buy_price)
            .where(Asset.user_id == user_id)
            .where(Asset.transaction_type == AssetTxType.buy)
        )
    ).all()
    buy_events = sorted(
        ((to_utc(d), t, Decimal(q), Decimal(p)) for d, t, q, p in buy_rows),
        key=lambda e: e[0],
    )

    sale_rows = (
        await db.execute(
            select(AssetLotSale.sold_at, Asset.type, AssetLotSale.amount)
            .join(Asset, Asset.id == AssetLotSale.asset_id)
            .where(AssetLotSale.user_id == user_id)
        )
    ).all()
    sale_events = sorted(
        ((to_utc(d), t, Decimal(a)) for d, t, a in sale_rows),
        key=lambda e: e[0],
    )

    return cash_events, buy_events, sale_events


def _values_at(
    as_of: datetime,
    opening_balance: Decimal,
    cash_events,
    buy_events,
    sale_events,
    rates: RateSet,
) -> SnapshotValues:
    cash = opening_balance + sum((amt for d, amt in cash_events if d <= as_of), Decimal(0))

    holdings: dict[str, Decimal] = {}
    cost_basis: dict[str, Decimal] = {}  # bilinmeyen tipler için maliyet değeri
    for d, asset_type, qty, price in buy_events:
        if d <= as_of:
            holdings[asset_type] = holdings.get(asset_type, Decimal(0)) + qty
            cost_basis[asset_type] = cost_basis.get(asset_type, Decimal(0)) + qty * price
    for d, asset_type, amount in sale_events:
        if d <= as_of and asset_type in holdings:
            prev = holdings[asset_type]
            holdings[asset_type] = prev - amount
            if prev > 0:
                cost_basis[asset_type] = cost_basis.get(asset_type, Decimal(0)) * (
                    holdings[asset_type] / prev
                )

    assets_try = Decimal(0)
    for asset_type, qty in holdings.items():
        if qty <= 0:
            continue
        unit = _rate_for_type(asset_type, rates)
        if unit is not None:
            assets_try += qty * unit
        else:
            assets_try += cost_basis.get(asset_type, Decimal(0))

    return SnapshotValues(cash_try=_round2(cash), assets_try=_round2(assets_try))


async def compute_snapshot(
    db: AsyncSession, user_id: uuid.UUID, as_of: datetime, rates: RateSet
) -> SnapshotValues:
    """Tek bir an için cash + assets hesabı. DB'ye yazmaz."""
    user = await db.get(User, user_id)
    opening = Decimal(user.opening_balance or 0) if user is not None else Decimal(0)
    cash_events, buy_events, sale_events = await _load_events(db, user_id)
    return _values_at(to_utc(as_of), opening, cash_events, buy_events, sale_events, rates)


async def _earliest_activity(db: AsyncSession, user: User) -> datetime | None:
    """İlk hareket: en eski işlem / varlık alımı / açılış bakiyesi tarihi."""
    candidates: list[datetime] = []
    tx_min = (
        await db.execute(
            select(Transaction.date)
            .where(Transaction.user_id == user.id)
            .order_by(Transaction.date.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if tx_min is not None:
        candidates.append(to_utc(tx_min))
    asset_min = (
        await db.execute(
            select(Asset.date)
            .where(Asset.user_id == user.id)
            .order_by(Asset.date.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if asset_min is not None:
        candidates.append(to_utc(asset_min))
    if user.opening_balance_date is not None:
        d = user.opening_balance_date
        candidates.append(datetime(d.year, d.month, d.day, tzinfo=_tz()).astimezone(timezone.utc))
    return min(candidates) if candidates else None


async def _upsert_snapshot(
    db: AsyncSession,
    user_id: uuid.UUID,
    month_key: str,
    captured_at: datetime,
    values: SnapshotValues,
    rates: RateSet,
    *,
    is_final: bool,
    source: str,
) -> NetWorthSnapshot:
    """Dondurulmuş (is_final) ay asla üzerine yazılmaz."""
    existing = (
        await db.execute(
            select(NetWorthSnapshot)
            .where(NetWorthSnapshot.user_id == user_id)
            .where(NetWorthSnapshot.month_key == month_key)
        )
    ).scalar_one_or_none()

    if existing is not None:
        if existing.is_final:
            return existing
        existing.captured_at = captured_at
        existing.is_final = is_final
        existing.source = source
        existing.cash_try = values.cash_try
        existing.assets_try = values.assets_try
        existing.net_worth_try = values.net_worth_try
        existing.usd_try = rates.usd_try
        existing.eur_try = rates.eur_try
        existing.gold_gram_try = rates.gold_gram_try
        return existing

    row = NetWorthSnapshot(
        user_id=user_id,
        month_key=month_key,
        captured_at=captured_at,
        is_final=is_final,
        source=source,
        cash_try=values.cash_try,
        assets_try=values.assets_try,
        net_worth_try=values.net_worth_try,
        usd_try=rates.usd_try,
        eur_try=rates.eur_try,
        gold_gram_try=rates.gold_gram_try,
    )
    db.add(row)
    return row


def _closed_months(earliest: datetime, now_local: datetime) -> list[tuple[int, int]]:
    """İlk hareket ayından içinde bulunulan aya kadar (hariç) ay listesi, 36 ay sınırıyla."""
    tz = _tz()
    first_local = earliest.astimezone(tz)
    start_y, start_m = first_local.year, first_local.month
    cur_y, cur_m = now_local.year, now_local.month

    # En fazla 36 ay geriye.
    min_y, min_m = _shift_month(cur_y, cur_m, -MAX_BACKFILL_MONTHS)
    if (start_y, start_m) < (min_y, min_m):
        start_y, start_m = min_y, min_m

    months: list[tuple[int, int]] = []
    y, m = start_y, start_m
    while (y, m) < (cur_y, cur_m):
        months.append((y, m))
        y, m = _shift_month(y, m, 1)
    return months


async def ensure_snapshots(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Kullanıcının ilk hareketinden bu yana eksik kapanmış ayları doldurur. Idempotent.

    Aynı kullanıcının iki cihazdan eşzamanlı isteğine karşı users satırı
    kilitlenir; unique constraint ikinci yazmayı zaten engeller.
    """
    user = (
        await db.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()
    if user is None:
        raise AppError(404, "user-not-found", "Kullanıcı bulunamadı.")

    earliest = await _earliest_activity(db, user)
    if earliest is None:
        return

    now_local = now_utc().astimezone(_tz())
    months = _closed_months(earliest, now_local)
    if not months:
        return

    existing_final = {
        row[0]
        for row in (
            await db.execute(
                select(NetWorthSnapshot.month_key)
                .where(NetWorthSnapshot.user_id == user_id)
                .where(NetWorthSnapshot.is_final.is_(True))
            )
        ).all()
    }

    missing = [(y, m) for y, m in months if _month_key(y, m) not in existing_final]
    if not missing:
        await db.commit()
        return

    opening = Decimal(user.opening_balance or 0)
    cash_events, buy_events, sale_events = await _load_events(db, user_id)

    for y, m in missing:
        rates = await market_service.get_rates_for_date(db, _month_last_day(y, m))
        as_of = _month_end_moment_utc(y, m)
        values = _values_at(as_of, opening, cash_events, buy_events, sale_events, rates)
        await _upsert_snapshot(
            db,
            user_id,
            _month_key(y, m),
            as_of,
            values,
            rates,
            is_final=True,
            source="estimated" if rates.estimated else "backfill",
        )
    await db.commit()


async def refresh_current_month(db: AsyncSession, user_id: uuid.UUID) -> NetWorthSnapshot:
    """İçinde bulunulan ayın canlı snapshot'ı — her istekte yeniden hesaplanır."""
    now = now_utc()
    now_local = now.astimezone(_tz())
    rates = await market_service.get_rates_for_date(db, now_local.date())
    values = await compute_snapshot(db, user_id, now, rates)
    row = await _upsert_snapshot(
        db,
        user_id,
        _month_key(now_local.year, now_local.month),
        now,
        values,
        rates,
        is_final=False,
        source="live",
    )
    await db.commit()
    return row


def _unit_value(snapshot: NetWorthSnapshot, unit: str) -> Decimal:
    net = Decimal(snapshot.net_worth_try)
    if unit == "try":
        return _round2(net)
    if unit == "usd":
        return _round2(net / Decimal(snapshot.usd_try))
    if unit == "gold":
        return _round2(net / Decimal(snapshot.gold_gram_try))
    raise ValueError(unit)


_UNIT_SYMBOLS = {"try": "₺", "usd": "$", "gold": "gr"}


async def build_report(
    db: AsyncSession, user_id: uuid.UUID, months: int = 6, compare_months: int = 3
) -> dict:
    """ensure_snapshots + içinde bulunulan ayın canlı hesabı + delta'lar."""
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "user-not-found", "Kullanıcı bulunamadı.")
    if user.opening_balance_date is None:
        raise AppError(
            400,
            "OPENING_BALANCE_REQUIRED",
            "Alım gücü karnesi için önce açılış bakiyesi girilmeli.",
        )

    await ensure_snapshots(db, user_id)
    current = await refresh_current_month(db, user_id)

    rows = list(
        (
            await db.execute(
                select(NetWorthSnapshot)
                .where(NetWorthSnapshot.user_id == user_id)
                .order_by(NetWorthSnapshot.month_key.desc())
                .limit(months)
            )
        )
        .scalars()
        .all()
    )
    rows.reverse()  # kronolojik sıra

    # changePct referansı: compare_months önceki snapshot (yoksa mevcut en eski).
    reference: NetWorthSnapshot | None = None
    if len(rows) >= 2:
        idx = len(rows) - 1 - compare_months
        reference = rows[max(idx, 0)]
        if reference.month_key == current.month_key:
            reference = rows[0] if rows[0].month_key != current.month_key else None

    units = {}
    for unit in ("try", "usd", "gold"):
        value = _unit_value(current, unit)
        change_pct = None
        change_abs = None
        if reference is not None:
            ref_value = _unit_value(reference, unit)
            change_abs = _round2(value - ref_value)
            if ref_value != 0:
                change_pct = _round2((value - ref_value) / ref_value * 100)
        units[unit] = {
            "value": float(value),
            "changePct": float(change_pct) if change_pct is not None else None,
            "changeAbs": float(change_abs) if change_abs is not None else None,
            "symbol": _UNIT_SYMBOLS[unit],
        }

    from ..serializers import net_worth_series_item

    return {
        "currentMonth": current.month_key,
        "isBackfilled": user.net_worth_backfilled_at is not None,
        "units": units,
        "breakdown": {
            "cashTry": float(current.cash_try),
            "assetsTry": float(current.assets_try),
        },
        "series": [net_worth_series_item(s) for s in rows],
        "insight": None,  # router AI yorumunu ekler (zorunlu bağımlılık değil)
    }


async def run_backfill(db: AsyncSession, user_id: uuid.UUID) -> dict:
    """Tek seferlik geçmiş doldurma. Idempotent — ikinci çağrı işlem yapmaz."""
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "user-not-found", "Kullanıcı bulunamadı.")
    if user.net_worth_backfilled_at is not None:
        return {"status": "completed", "alreadyBackfilled": True}

    earliest = await _earliest_activity(db, user)
    if earliest is None:
        raise AppError(
            400, "NOT_ENOUGH_HISTORY", "Geçmiş doldurmak için en az bir hareket gerekli."
        )

    # market_rate_history toplu doldurulur: eksik günler için dış API,
    # sıralı ve 200 ms aralıklı (rate limit önlemi — mimari.md Bölüm 5).
    if earliest is not None:
        import asyncio

        from ..models import MarketRateHistory

        now_local = now_utc().astimezone(_tz())
        for y, m in _closed_months(earliest, now_local):
            day = _month_last_day(y, m)
            if await db.get(MarketRateHistory, day) is None:
                await market_service.get_rates_for_date(db, day)
                await asyncio.sleep(0.2)

    await ensure_snapshots(db, user_id)

    # Damga — ikinci kez çalıştırılmaz.
    user = await db.get(User, user_id)
    user.net_worth_backfilled_at = now_utc()
    await db.commit()
    return {"status": "completed", "alreadyBackfilled": False}


async def reset_snapshots(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Açılış bakiyesi değişince tüm net değer kayar: snapshot'lar silinir,
    backfill damgası kaldırılır; sonraki istek her şeyi yeniden hesaplar."""
    from sqlalchemy import delete, update

    await db.execute(delete(NetWorthSnapshot).where(NetWorthSnapshot.user_id == user_id))
    await db.execute(
        update(User).where(User.id == user_id).values(net_worth_backfilled_at=None)
    )
