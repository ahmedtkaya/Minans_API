"""Model paketinin paylaşılan tip ve kolon yardımcıları."""
from __future__ import annotations

import uuid

from sqlalchemy import JSON, Column, DateTime, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB

# Dialect'e göre değişen tipler: PostgreSQL'de native UUID + JSONB,
# diğer sürücülerde (ör. test için SQLite) taşınabilir karşılıkları.
UUIDType = Uuid(as_uuid=True)
JSONType = JSON().with_variant(JSONB, "postgresql")


def uuid_pk() -> Column:
    return Column(UUIDType, primary_key=True, default=uuid.uuid4)


def ts(**kw) -> Column:
    """timezone'lu TIMESTAMPTZ kolonu."""
    return Column(DateTime(timezone=True), **kw)


def created_ts() -> Column:
    return ts(nullable=False, server_default=func.now())
