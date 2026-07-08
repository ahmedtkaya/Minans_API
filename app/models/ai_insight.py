"""ai_insights tablosu (backend.md Bölüm 12). Kullanıcı başına günde 1 analiz."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Text, UniqueConstraint

from ..database import Base
from .base import JSONType, UUIDType, created_ts, ts, uuid_pk


class AiInsight(Base):
    __tablename__ = "ai_insights"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    date_key = Column(Text, nullable=False)  # 'YYYY-MM-DD' (kullanıcının günü)
    insights = Column(JSONType, nullable=False)  # AiInsight[] dizisi
    generated_at = created_ts()

    __table_args__ = (UniqueConstraint("user_id", "date_key", name="uq_ai_user_date"),)
