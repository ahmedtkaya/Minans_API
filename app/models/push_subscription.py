"""push_subscriptions tablosu (backend.md Bölüm 14). OneSignal eşleştirmesi."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Text, UniqueConstraint

from ..database import Base
from .base import UUIDType, created_ts, uuid_pk


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    onesignal_player_id = Column(Text, nullable=False)
    created_at = created_ts()

    __table_args__ = (
        UniqueConstraint("user_id", "onesignal_player_id", name="uq_push_user_player"),
    )
