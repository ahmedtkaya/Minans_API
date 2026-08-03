"""Sabit ödeme şemaları (backend.md Bölüm 11)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from ..models import TxType
from ..utils import UtcDatetime
from .common import ORMModel


class RecurringPaymentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    amount: float = Field(ge=0, le=1_000_000_000_000)
    type: TxType


class RecurringPaymentOut(ORMModel):
    id: str
    title: str
    amount: float
    type: TxType
    createdAt: UtcDatetime
