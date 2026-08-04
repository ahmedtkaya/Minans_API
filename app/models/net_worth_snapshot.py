"""net_worth_snapshots tablosu (mimari.md Bölüm 3.2).

Sadece TL değerleri + o günkü kurlar saklanır; USD/gram altın karşılıkları
serializer'da türetilir. Kapanmış aylar `is_final = true` ile dondurulur.
"""
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)

from ..database import Base
from .base import UUIDType, created_ts, ts, uuid_pk


class NetWorthSnapshot(Base):
    __tablename__ = "net_worth_snapshots"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    month_key = Column(String(7), nullable=False)  # '2026-07'
    captured_at = ts(nullable=False)  # ayın son günü (veya bugün)
    is_final = Column(Boolean, nullable=False, default=False)
    source = Column(String(16), nullable=False, default="live")  # live | backfill | estimated

    cash_try = Column(Numeric(18, 2), nullable=False)
    assets_try = Column(Numeric(18, 2), nullable=False)
    net_worth_try = Column(Numeric(18, 2), nullable=False)

    usd_try = Column(Numeric(18, 6), nullable=False)
    eur_try = Column(Numeric(18, 6), nullable=False)
    gold_gram_try = Column(Numeric(18, 6), nullable=False)

    created_at = created_ts()
    updated_at = ts(nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", "month_key", name="uq_net_worth_user_month"),
        CheckConstraint("usd_try > 0", name="ck_nw_usd_pos"),
        CheckConstraint("eur_try > 0", name="ck_nw_eur_pos"),
        CheckConstraint("gold_gram_try > 0", name="ck_nw_gold_pos"),
        Index("ix_net_worth_user_month", "user_id", month_key.desc()),
    )
