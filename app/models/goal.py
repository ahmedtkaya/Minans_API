"""goals + goal_contributions tabloları (hedef birikimler)."""
from __future__ import annotations

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Numeric, Text, func

from ..database import Base
from .base import UUIDType, created_ts, ts, uuid_pk


class Goal(Base):
    __tablename__ = "goals"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(Text, nullable=False)
    icon = Column(Text, nullable=False, default="savings")  # istemci ikon eşlemesi için etiket
    target_amount = Column(Numeric(18, 2), nullable=False)  # hedef tutar (TL)
    current_amount = Column(Numeric(18, 2), nullable=False, default=0)  # biriken tutar (TL)
    created_at = created_ts()
    updated_at = ts(nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("target_amount > 0", name="ck_goals_target_positive"),
        CheckConstraint("current_amount >= 0", name="ck_goals_current_nonnegative"),
        Index("idx_goals_user", "user_id", created_at.desc()),
    )


class GoalContribution(Base):
    """Hedefe yapılan para ekleme (+) / çekme (-) hareketleri."""

    __tablename__ = "goal_contributions"

    id = uuid_pk()
    goal_id = Column(UUIDType, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)  # pozitif: ekleme, negatif: çekme
    note = Column(Text, nullable=True)
    created_at = created_ts()

    __table_args__ = (Index("idx_goal_contrib_goal", "goal_id", created_at.desc()),)
