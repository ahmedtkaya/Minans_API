"""Şema paketi — tüm Pydantic şemaları tek noktadan re-export edilir."""
from __future__ import annotations

from .asset import (
    AssetCreate,
    AssetMonthlyStats,
    AssetOut,
    AssetSellRequest,
    AssetSellResponse,
    TotalValueResponse,
)
from .auth import (
    AuthResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserOut,
)
from .card import CardCreate, CardOut
from .common import ORMModel
from .goal import (
    GoalContributionCreate,
    GoalContributionOut,
    GoalCreate,
    GoalOut,
    GoalUpdate,
)
from .insight import InsightItem, InsightsResponse
from .market import MarketPrices
from .net_worth import (
    BackfillResponse,
    NetWorthBreakdown,
    NetWorthInsight,
    NetWorthRates,
    NetWorthReport,
    NetWorthSeriesItem,
    NetWorthSnapshotOut,
    NetWorthUnit,
    NetWorthUnits,
    OpeningBalanceRequest,
    OpeningBalanceResponse,
)
from .push import PushSubscribeRequest
from .recurring_payment import RecurringPaymentCreate, RecurringPaymentOut
from .stats import (
    BalanceResponse,
    ExpenseTrendResponse,
    IncomeExpenseResponse,
    MonthlyChangeResponse,
    SummaryResponse,
    TotalExpenseResponse,
)
from .transaction import TransactionCreate, TransactionOut, TransactionUpdate

__all__ = [
    "ORMModel",
    # auth
    "RegisterRequest",
    "LoginRequest",
    "RefreshRequest",
    "LogoutRequest",
    "DeleteAccountRequest",
    "ChangePasswordRequest",
    "UserOut",
    "AuthResponse",
    "TokenPair",
    # transactions
    "TransactionCreate",
    "TransactionUpdate",
    "TransactionOut",
    # goals
    "GoalCreate",
    "GoalUpdate",
    "GoalOut",
    "GoalContributionCreate",
    "GoalContributionOut",
    # assets
    "AssetCreate",
    "AssetOut",
    "AssetSellRequest",
    "AssetSellResponse",
    "TotalValueResponse",
    "AssetMonthlyStats",
    # cards
    "CardCreate",
    "CardOut",
    # recurring
    "RecurringPaymentCreate",
    "RecurringPaymentOut",
    # stats
    "BalanceResponse",
    "MonthlyChangeResponse",
    "IncomeExpenseResponse",
    "TotalExpenseResponse",
    "ExpenseTrendResponse",
    "SummaryResponse",
    # insights
    "InsightItem",
    "InsightsResponse",
    # market
    "MarketPrices",
    # net worth (alım gücü karnesi)
    "NetWorthUnit",
    "NetWorthUnits",
    "NetWorthRates",
    "NetWorthSeriesItem",
    "NetWorthBreakdown",
    "NetWorthInsight",
    "NetWorthReport",
    "NetWorthSnapshotOut",
    "BackfillResponse",
    "OpeningBalanceRequest",
    "OpeningBalanceResponse",
    # push
    "PushSubscribeRequest",
]
