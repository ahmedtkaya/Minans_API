"""Hedef birikim şemaları."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ..utils import UtcDatetime
from .common import ORMModel


class GoalCreate(BaseModel):
    name: str = Field(min_length=1)
    icon: str = Field(default="savings", min_length=1)
    targetAmount: float = Field(gt=0)
    currentAmount: float = Field(default=0, ge=0)


class GoalUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1)
    icon: Optional[str] = Field(default=None, min_length=1)
    targetAmount: Optional[float] = Field(default=None, gt=0)


class GoalContributionCreate(BaseModel):
    amount: float  # pozitif: para ekle, negatif: para çek
    note: Optional[str] = None


class GoalOut(ORMModel):
    id: str
    name: str
    icon: str
    targetAmount: float
    currentAmount: float
    progress: float  # yüzde (0-100, hedef aşılırsa 100'ü geçebilir)
    completed: bool
    createdAt: UtcDatetime
    updatedAt: UtcDatetime


class GoalContributionOut(ORMModel):
    id: str
    goalId: str
    amount: float
    note: Optional[str]
    createdAt: UtcDatetime
