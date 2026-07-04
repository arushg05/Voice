"""Core Pydantic models for VocalTrade. ORM models live in vocaltrade.db.models."""
from __future__ import annotations

import hashlib
from enum import Enum
from typing import Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Action(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    OPTIONS = "OPTIONS"
    FUTURES = "FUTURES"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class OptionRight(str, Enum):
    CALL = "CALL"
    PUT = "PUT"


class Moneyness(str, Enum):
    ATM = "ATM"
    ITM = "ITM"
    OTM = "OTM"


class ExpiryTerm(str, Enum):
    CURRENT = "CURRENT"
    NEXT = "NEXT"


class TriggerType(str, Enum):
    CROSS_ABOVE = "CROSS_ABOVE"
    CROSS_BELOW = "CROSS_BELOW"
    TOUCH = "TOUCH"


class IndicatorType(str, Enum):
    RSI = "RSI"
    SMA = "SMA"
    VWAP = "VWAP"


class OrderState(str, Enum):
    PARSED = "PARSED"
    CONFIRMED = "CONFIRMED"
    RISK_CHECKED = "RISK_CHECKED"
    SUBMITTED = "SUBMITTED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


# ---------------------------------------------------------------------------
# Pydantic payload models
# ---------------------------------------------------------------------------

class PriceTrigger(BaseModel):
    trigger_type: TriggerType
    price: float


class IndicatorTrigger(BaseModel):
    indicator: IndicatorType
    period: int
    timeframe_minutes: int = 1440  # Default to daily if not spoken
    trigger_type: TriggerType
    threshold: float


class CrossAssetTrigger(BaseModel):
    trigger_symbol: str
    trigger_type: TriggerType
    price: float


class SpreadLeg(BaseModel):
    action: Action
    right: OptionRight
    strike: float
    quantity: int


class ValidatedOrderPayload(BaseModel):
    """The canonical, fully validated order structure produced by the NLP layer."""
    action: Action
    asset_class: AssetClass
    symbol: str
    quantity: int
    order_type: OrderType
    limit_price: Optional[float] = None
    stop_price: Optional[float] = None

    # Options fields
    right: Optional[OptionRight] = None
    strike: Optional[float] = None
    expiry: Optional[str] = None          # explicit contract expiry (YYYY-MM-DD)
    moneyness: Optional[Moneyness] = None  # dynamic term before resolution
    expiry_term: Optional[ExpiryTerm] = None  # dynamic term before resolution
    contract_id: Optional[str] = None     # resolved after ContractResolver

    # Spread (multi-leg)
    legs: Optional[list[SpreadLeg]] = None

    # Condition (price or indicator)
    price_trigger: Optional[PriceTrigger] = None
    indicator_trigger: Optional[IndicatorTrigger] = None
    cross_asset_trigger: Optional[CrossAssetTrigger] = None

    # Metadata
    order_id: Optional[str] = None
    is_gtc: bool = False

    def payload_hash(self) -> str:
        """SHA-256 of the canonical JSON representation."""
        canonical = self.model_dump_json(exclude={"order_id"})
        return hashlib.sha256(canonical.encode()).hexdigest()
