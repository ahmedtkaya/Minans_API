"""İstatistik/dashboard şemaları (backend.md Bölüm 7)."""
from __future__ import annotations

from pydantic import BaseModel


class BalanceResponse(BaseModel):
    balance: float


class MonthlyChangeResponse(BaseModel):
    changePercent: float


class IncomeExpenseResponse(BaseModel):
    income: float
    expense: float


class TotalExpenseResponse(BaseModel):
    totalExpense: float


class ExpenseTrendResponse(BaseModel):
    buckets: list[float]


class SummaryResponse(BaseModel):
    balance: float
    monthlyChangePercent: float
    income: float
    expense: float
    expenseByCategory: dict[str, float]
    expenseByCard: dict[str, float]
    expenseTrend: list[float]
