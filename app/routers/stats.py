"""Dashboard & rapor agregasyonları (backend.md Bölüm 7)."""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database import get_db
from ..schemas import (
    BalanceResponse,
    ExpenseTrendResponse,
    IncomeExpenseResponse,
    MonthlyChangeResponse,
    SummaryResponse,
    TotalExpenseResponse,
)
from ..security import get_current_user_id
from ..services import stats_service
from ..utils import start_date_for_filter

router = APIRouter(prefix="/api/stats", tags=["stats"])


def _start(filter: Optional[str]):
    return start_date_for_filter(filter, settings.default_timezone)


@router.get("/balance", response_model=BalanceResponse)
async def balance(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return {"balance": await stats_service.get_balance(db, user_id, _start(filter))}


@router.get("/monthly-change", response_model=MonthlyChangeResponse)
async def monthly_change(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return {"changePercent": await stats_service.get_monthly_change_percent(db, user_id)}


@router.get("/income-expense", response_model=IncomeExpenseResponse)
async def income_expense(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return await stats_service.get_income_expense(db, user_id, _start(filter))


@router.get("/expense-by-category")
async def expense_by_category(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return await stats_service.get_expense_by_category(db, user_id, _start(filter))


@router.get("/expense-by-card")
async def expense_by_card(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return await stats_service.get_expense_by_card(db, user_id, _start(filter))


@router.get("/total-expense", response_model=TotalExpenseResponse)
async def total_expense(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return {"totalExpense": await stats_service.get_total_expense(db, user_id, _start(filter))}


@router.get("/expense-trend", response_model=ExpenseTrendResponse)
async def expense_trend(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return {"buckets": await stats_service.get_expense_trend(db, user_id, _start(filter))}


@router.get("/summary", response_model=SummaryResponse)
async def summary(
    filter: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    start = _start(filter)
    income_expense = await stats_service.get_income_expense(db, user_id, start)
    return {
        "balance": await stats_service.get_balance(db, user_id, start),
        "monthlyChangePercent": await stats_service.get_monthly_change_percent(db, user_id),
        "income": income_expense["income"],
        "expense": income_expense["expense"],
        "expenseByCategory": await stats_service.get_expense_by_category(db, user_id, start),
        "expenseByCard": await stats_service.get_expense_by_card(db, user_id, start),
        "expenseTrend": await stats_service.get_expense_trend(db, user_id, start),
    }
