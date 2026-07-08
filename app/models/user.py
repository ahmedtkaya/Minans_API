"""users + refresh_tokens tabloları (backend.md Bölüm 3-4)."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Index, Integer, String, Text, func

from ..database import Base
from .base import UUIDType, created_ts, ts, uuid_pk


class User(Base):
    __tablename__ = "users"

    id = uuid_pk()
    first_name = Column(Text, nullable=False)
    last_name = Column(Text, nullable=False)
    email = Column(Text, nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    created_at = created_ts()
    updated_at = ts(nullable=False, server_default=func.now(), onupdate=func.now())


class RefreshToken(Base):
    """Logout/refresh iptali için ek tablo (spec şemasına ek)."""

    __tablename__ = "refresh_tokens"

    id = uuid_pk()
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    jti = Column(String, nullable=False, unique=True)
    revoked = Column(Integer, nullable=False, default=0)  # 0/1
    expires_at = ts(nullable=False)
    created_at = created_ts()

    __table_args__ = (Index("idx_refresh_user", "user_id"),)
