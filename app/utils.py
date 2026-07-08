"""Zaman filtresi ve tarih yardımcıları (kullanıcı yerel saati bazlı)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from pydantic import PlainSerializer
from typing_extensions import Annotated


def _iso_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# Pydantic çıktılarında tarihleri ISO 8601 UTC ("...Z") olarak serialize eder.
UtcDatetime = Annotated[datetime, PlainSerializer(_iso_z, return_type=str, when_used="json")]


def to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def start_date_for_filter(filter_name: Optional[str], tz_name: str) -> Optional[datetime]:
    """`today|week|month|year` için başlangıç tarihini (UTC) döner."""
    if not filter_name:
        return None
    tz = ZoneInfo(tz_name)
    now = datetime.now(tz)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if filter_name == "today":
        start = midnight
    elif filter_name == "week":
        # Haftanın Pazartesi'si (weekday: Pazartesi=0)
        start = midnight - timedelta(days=now.weekday())
    elif filter_name == "month":
        start = midnight.replace(day=1)
    elif filter_name == "year":
        start = midnight.replace(month=1, day=1)
    else:
        return None
    return start.astimezone(timezone.utc)


def month_start(tz_name: str, offset_months: int = 0) -> datetime:
    """Geçerli aydan `offset_months` kaydırılmış ayın 1'i (UTC)."""
    tz = ZoneInfo(tz_name)
    now = datetime.now(tz)
    total = (now.year * 12 + (now.month - 1)) + offset_months
    year, month = divmod(total, 12)
    month += 1
    return datetime(year, month, 1, tzinfo=tz).astimezone(timezone.utc)
