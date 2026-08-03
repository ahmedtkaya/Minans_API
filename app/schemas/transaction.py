"""İşlem şemaları (backend.md Bölüm 6)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ..models import TxType
from ..utils import UtcDatetime
from .common import ORMModel


class TransactionCreate(BaseModel):
    amount: float = Field(ge=0, le=1_000_000_000_000)
    type: TxType
    category: str = Field(default="other", max_length=64)
    note: Optional[str] = Field(default=None, max_length=500)
    cardId: Optional[str] = Field(default=None, max_length=64)
    date: UtcDatetime


class TransactionUpdate(BaseModel):
    amount: Optional[float] = Field(default=None, ge=0, le=1_000_000_000_000)
    type: Optional[TxType] = None
    category: Optional[str] = Field(default=None, max_length=64)
    note: Optional[str] = Field(default=None, max_length=500)
    cardId: Optional[str] = Field(default=None, max_length=64)
    date: Optional[UtcDatetime] = None


class TransactionOut(ORMModel):
    id: str
    amount: float
    type: TxType
    category: str
    note: Optional[str] = None
    cardId: Optional[str] = None
    date: UtcDatetime
    createdAt: UtcDatetime
