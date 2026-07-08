"""recurring_payments tablosu (backend.md Bölüm 11)."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Index, Numeric, Text
from sqlalchemy import Enum as SAEnum

from ..database import Base
from .base import UUIDType, created_ts, uuid_pk
from .enums import TxType


class RecurringPayment(Base):
    __tablename__ = "recurring_payments"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(Text, nullable=False)  # örn: Maaş, Kira
    amount = Column(Numeric(18, 2), nullable=False)
    type = Column(SAEnum(TxType, name="tx_type"), nullable=False)
    created_at = created_ts()

    __table_args__ = (Index("idx_recur_user", "user_id", created_at.desc()),)
