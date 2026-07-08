"""Ortak enum tipleri (backend.md Bölüm 5)."""
from __future__ import annotations

import enum


class TxType(str, enum.Enum):
    income = "income"
    expense = "expense"


class CardTypeEnum(str, enum.Enum):
    debit = "debit"
    credit = "credit"


class BankTypeEnum(str, enum.Enum):
    garantiBbva = "garantiBbva"
    vakifbank = "vakifbank"
    halkbank = "halkbank"
    isbank = "isbank"
    yapikredi = "yapikredi"
    akbank = "akbank"
    ziraatbank = "ziraatbank"
    denizbank = "denizbank"
    finansbank = "finansbank"
    teb = "teb"
    sekerbank = "sekerbank"
    ingbank = "ingbank"
    hsbc = "hsbc"
    kuveytturk = "kuveytturk"
    albaraka = "albaraka"
    other = "other"


class AssetTxType(str, enum.Enum):
    buy = "buy"
    sell = "sell"
