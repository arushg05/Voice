"""GTC overnight recalculation — Celery Beat task run at market open."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Protocol


class GTCOrderRecord:
    """Row from the database representing an active GTC conditional order."""
    def __init__(self, order_id: str, symbol: str, trigger_price: float) -> None:
        self.order_id = order_id
        self.symbol = symbol
        self.trigger_price = trigger_price


class GTCOrderDB(Protocol):
    """Minimal DB interface for the GTC task."""
    def get_active_gtc_orders(self) -> list[GTCOrderRecord]: ...
    def cancel_order(self, order_id: str, reason: str) -> None: ...


class MarketData(Protocol):
    """Provides opening price and liquidity for gap checks."""
    def get_current_open(self, symbol: str) -> float: ...
    def get_prev_close(self, symbol: str) -> float: ...
    def is_liquid(self, symbol: str) -> bool: ...


@dataclass
class GTCRecalcResult:
    order_id: str
    cancelled: bool
    reason: Optional[str] = None


class GTCRecalcTask:
    """Validates active GTC orders at market open and cancels unsafe ones.

    Parameters
    ----------
    gap_tolerance:
        Maximum allowed gap (as a fraction, e.g. 0.02 = 2%).
    """

    def __init__(
        self,
        db: GTCOrderDB,
        market_data: MarketData,
        gap_tolerance: float = 0.02,
    ) -> None:
        self._db = db
        self._market = market_data
        self._gap_tolerance = gap_tolerance

    def run(self) -> list[GTCRecalcResult]:
        """Fetch active GTC orders and cancel any that breach tolerances."""
        orders = self._db.get_active_gtc_orders()
        results: list[GTCRecalcResult] = []
        for order in orders:
            result = self._evaluate(order)
            results.append(result)
        return results

    # ------------------------------------------------------------------
    def _evaluate(self, order: GTCOrderRecord) -> GTCRecalcResult:
        if not self._market.is_liquid(order.symbol):
            self._db.cancel_order(order.order_id, "Insufficient liquidity at market open")
            return GTCRecalcResult(order.order_id, cancelled=True, reason="liquidity")

        prev_close = self._market.get_prev_close(order.symbol)
        current_open = self._market.get_current_open(order.symbol)
        if prev_close > 0:
            gap = abs(current_open - prev_close) / prev_close
        else:
            gap = 0.0

        if gap > self._gap_tolerance:
            reason = f"Gap {gap:.2%} exceeds tolerance {self._gap_tolerance:.2%}"
            self._db.cancel_order(order.order_id, reason)
            return GTCRecalcResult(order.order_id, cancelled=True, reason="gap")

        return GTCRecalcResult(order.order_id, cancelled=False)
