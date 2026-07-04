"""Risk gate service — pre-trade margin check and slippage conversion."""
from __future__ import annotations

from typing import Any, Protocol

from vocaltrade.models import AssetClass, OrderType, ValidatedOrderPayload


class MarginError(Exception):
    """Raised when the account has insufficient margin for the order."""


class BrokerState(Protocol):
    """Snapshot of broker account state injected for testing."""
    def get_margin_available(self) -> float: ...
    def get_bid_ask(self, symbol: str, contract_id: str | None) -> tuple[float, float]: ...


class RiskGate:
    """Validates an order payload before it reaches ExecutionService."""

    SLIPPAGE_BUFFER = 0.01  # 1.0%
    # Rough margin requirement: 20% of notional for equities (simplified).
    MARGIN_RATE = 0.20

    def __init__(self, broker_state: BrokerState) -> None:
        self._state = broker_state

    def check(self, payload: ValidatedOrderPayload) -> ValidatedOrderPayload:
        """Run all pre-trade checks. Returns (possibly mutated) payload.

        Raises ``MarginError`` if margin is insufficient.
        """
        payload = self._check_margin(payload)
        payload = self._apply_slippage_conversion(payload)
        return payload

    # ------------------------------------------------------------------
    def _check_margin(self, payload: ValidatedOrderPayload) -> ValidatedOrderPayload:
        available = self._state.get_margin_available()
        bid, ask = self._state.get_bid_ask(payload.symbol, payload.contract_id)
        mid = (bid + ask) / 2
        required = mid * payload.quantity * self.MARGIN_RATE
        if available < required:
            raise MarginError(
                f"Insufficient margin: required {required:.2f}, available {available:.2f}."
            )
        return payload

    def _apply_slippage_conversion(
        self, payload: ValidatedOrderPayload
    ) -> ValidatedOrderPayload:
        """Convert MARKET orders on derivatives to LIMIT + 1% buffer."""
        if (
            payload.asset_class in (AssetClass.OPTIONS, AssetClass.FUTURES)
            and payload.order_type == OrderType.MARKET
        ):
            _, ask = self._state.get_bid_ask(payload.symbol, payload.contract_id)
            limit_price = round(ask * (1 + self.SLIPPAGE_BUFFER), 2)
            return payload.model_copy(
                update={"order_type": OrderType.LIMIT, "limit_price": limit_price}
            )
        return payload
