"""ai_insights tablosu (backend.md Bölüm 12). Kullanıcı başına günde 1 analiz."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, String, Text, UniqueConstraint

from ..database import Base
from .base import JSONType, UUIDType, created_ts, ts, uuid_pk


class AiInsight(Base):
    __tablename__ = "ai_insights"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # 'spending' → date_key 'YYYY-MM-DD' (günlük); 'net_worth' → 'YYYY-MM' (aylık).
    kind = Column(String(24), nullable=False, default="spending", server_default="spending")
    date_key = Column(Text, nullable=False)
    insights = Column(JSONType, nullable=False)  # spending: AiInsight[]; net_worth: {try,usd,gold}
    generated_at = created_ts()

    __table_args__ = (UniqueConstraint("user_id", "kind", "date_key", name="uq_ai_user_kind_date"),)
