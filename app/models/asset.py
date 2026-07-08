"""assets tablosu (backend.md Bölüm 9). FIFO satış iş mantığı asset_service'te."""
from __future__ import annotations

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Numeric, Text
from sqlalchemy import Enum as SAEnum

from ..database import Base
from .base import UUIDType, created_ts, ts, uuid_pk
from .enums import AssetTxType


class Asset(Base):
    __tablename__ = "assets"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type = Column(Text, nullable=False)  # 'gold' | 'usd' | 'eur'
    quantity = Column(Numeric(18, 6), nullable=False)
    buy_price = Column(Numeric(18, 2), nullable=False)  # birim fiyat (alış/satış anı)
    transaction_type = Column(
        SAEnum(AssetTxType, name="asset_tx_type"), nullable=False, default=AssetTxType.buy
    )
    date = ts(nullable=False)
    created_at = created_ts()

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_assets_qty_pos"),
        Index("idx_assets_user_date", "user_id", "date"),
        Index("idx_assets_user_type", "user_id", "type"),
    )
