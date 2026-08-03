"""Push abonelik şemaları (backend.md Bölüm 14)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class PushSubscribeRequest(BaseModel):
    onesignalPlayerId: str = Field(min_length=1, max_length=128)
