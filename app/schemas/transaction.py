"""İşlem şemaları (backend.md Bölüm 6)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ..models import TxType
from ..utils import UtcDatetime
from .common import ORMModel


class TransactionCreate(BaseModel):
    amount: float = Field(ge=0)
    type: TxType
    category: str = "other"
    note: Optional[str] = None
    cardId: Optional[str] = None
    date: UtcDatetime


class TransactionUpdate(BaseModel):
    amount: Optional[float] = Field(default=None, ge=0)
    type: Optional[TxType] = None
    category: Optional[str] = None
    note: Optional[str] = None
    cardId: Optional[str] = None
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
