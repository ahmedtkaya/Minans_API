"""cards tablosu (backend.md Bölüm 10). Gerçek kart numarası saklanmaz, son 4 hane."""
from __future__ import annotations

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Text
from sqlalchemy import Enum as SAEnum

from ..database import Base
from .base import UUIDType, created_ts, uuid_pk
from .enums import BankTypeEnum, CardTypeEnum


class Card(Base):
    __tablename__ = "cards"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    last_four_digits = Column(Text, nullable=False)
    bank = Column(SAEnum(BankTypeEnum, name="bank_type"), nullable=False, default=BankTypeEnum.other)
    card_type = Column(
        SAEnum(CardTypeEnum, name="card_type"), nullable=False, default=CardTypeEnum.debit
    )
    created_at = created_ts()

    __table_args__ = (
        CheckConstraint("length(last_four_digits) = 4", name="ck_cards_last_four"),
        Index("idx_cards_user", "user_id", created_at.desc()),
    )
