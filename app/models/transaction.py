"""transactions tablosu (backend.md Bölüm 6)."""
from __future__ import annotations

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Numeric, Text
from sqlalchemy import Enum as SAEnum

from ..database import Base
from .base import UUIDType, created_ts, ts, uuid_pk
from .enums import TxType


class Transaction(Base):
    __tablename__ = "transactions"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)
    type = Column(SAEnum(TxType, name="tx_type"), nullable=False)
    category = Column(Text, nullable=False, default="other")
    note = Column(Text, nullable=True)
    # ödendiği kart; NULL ise nakit ("nakit")
    card_id = Column(UUIDType, ForeignKey("cards.id", ondelete="SET NULL"), nullable=True)
    date = ts(nullable=False)
    created_at = created_ts()

    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_tx_amount_nonneg"),
        Index("idx_tx_user_date", "user_id", date.desc()),
        Index("idx_tx_user_type", "user_id", "type"),
    )
