"""AI içgörü şemaları (backend.md Bölüm 12)."""
from __future__ import annotations

from pydantic import BaseModel


class InsightItem(BaseModel):
    type: str  # warning | suggestion | positive | trend
    title: str
    body: str


class InsightsResponse(BaseModel):
    fromCache: bool
    dateKey: str
    insights: list[InsightItem]
