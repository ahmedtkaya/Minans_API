"""Model paketi — tüm tablolar tek noktadan re-export edilir.

Bu modül import edildiğinde bütün model sınıfları yüklenir; böylece
`Base.metadata.create_all` tüm tabloları görür.
"""
from __future__ import annotations

from ..database import Base
from .ai_insight import AiInsight
from .asset import Asset
from .asset_lot_sale import AssetLotSale
from .base import JSONType, UUIDType, created_ts, ts, uuid_pk
from .card import Card
from .enums import AssetTxType, BankTypeEnum, CardTypeEnum, TxType
from .goal import Goal, GoalContribution
from .market_rate_history import MarketRateHistory
from .net_worth_snapshot import NetWorthSnapshot
from .push_subscription import PushSubscription
from .recurring_payment import RecurringPayment
from .transaction import Transaction
from .user import RefreshToken, User

__all__ = [
    "Base",
    # tipler / yardımcılar
    "UUIDType",
    "JSONType",
    "uuid_pk",
    "ts",
    "created_ts",
    # enums
    "TxType",
    "CardTypeEnum",
    "BankTypeEnum",
    "AssetTxType",
    # modeller
    "User",
    "RefreshToken",
    "Card",
    "Transaction",
    "Goal",
    "GoalContribution",
    "Asset",
    "AssetLotSale",
    "RecurringPayment",
    "AiInsight",
    "PushSubscription",
    "NetWorthSnapshot",
    "MarketRateHistory",
]
