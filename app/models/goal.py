"""goals tablosu (backend.md Bölüm 8)."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Index, Numeric, Text

from ..database import Base
from .base import UUIDType, created_ts, uuid_pk


class Goal(Base):
    __tablename__ = "goals"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(Text, nullable=False)
    type = Column(Text, nullable=False)  # varlık türü: 'gold' | 'usd' | 'eur'
    amount = Column(Numeric(18, 6), nullable=False)  # hedef miktar
    unit = Column(Text, nullable=False)  # birim etiketi
    buy_price = Column(Numeric(18, 2), nullable=False)  # hedef anındaki birim fiyat
    created_at = created_ts()

    __table_args__ = (Index("idx_goals_user", "user_id", created_at.desc()),)
