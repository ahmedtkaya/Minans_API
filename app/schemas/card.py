"""Kart şemaları (backend.md Bölüm 10)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from ..models import BankTypeEnum, CardTypeEnum
from ..utils import UtcDatetime
from .common import ORMModel


class CardCreate(BaseModel):
    lastFourDigits: str = Field(min_length=4, max_length=4)
    bank: str = Field(default="other", max_length=50)
    cardType: CardTypeEnum = CardTypeEnum.debit


class CardOut(ORMModel):
    id: str
    lastFourDigits: str
    bank: BankTypeEnum
    cardType: CardTypeEnum
    createdAt: UtcDatetime
