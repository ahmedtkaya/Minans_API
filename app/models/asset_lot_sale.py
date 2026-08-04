"""asset_lot_sales tablosu (mimari.md Bölüm 2.2b) — lot bazlı satış defteri.

FIFO satış artık `assets` alış (lot) satırlarını silmez/azaltmaz; her lottan
düşülen miktar buraya yazılır. Böylece `kalanMiktar_lot(t) = lot.quantity −
Σ(satışlar ≤ t)` ile geçmiş her an için portföy yeniden kurulabilir.
"""
from __future__ import annotations

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Numeric

from ..database import Base
from .base import UUIDType, created_ts, ts, uuid_pk


class AssetLotSale(Base):
    __tablename__ = "asset_lot_sales"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    asset_id = Column(UUIDType, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    amount = Column(Numeric(18, 6), nullable=False)
    unit_price = Column(Numeric(18, 6), nullable=False)
    sold_at = ts(nullable=False)
    transaction_id = Column(
        UUIDType, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    created_at = created_ts()

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_lot_sale_amount_pos"),
        Index("ix_asset_lot_sales_user_date", "user_id", "sold_at"),
        Index("ix_asset_lot_sales_asset", "asset_id"),
    )
