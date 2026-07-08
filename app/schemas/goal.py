"""Hedef şemaları (backend.md Bölüm 8)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from ..utils import UtcDatetime
from .common import ORMModel


class GoalCreate(BaseModel):
    name: str = Field(min_length=1)
    type: str
    amount: float
    unit: str
    buyPrice: float


class GoalOut(ORMModel):
    id: str
    name: str
    type: str
    amount: float
    unit: str
    buyPrice: float
    createdAt: UtcDatetime
