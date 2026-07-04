"""Execution service — broker gateway abstraction."""
from __future__ import annotations

from typing import Any, Protocol

from vocaltrade.models import AssetClass, OrderType, ValidatedOrderPayload


class BrokerClient(Protocol):
    """Minimal interface a broker adapter must implement."""
    def place_order(self, order: dict[str, Any]) -> str: ...
    def place_combo_order(self, legs: list[dict[str, Any]], net_price: float) -> str: ...
    def get_margin_available(self) -> float: ...
    def get_bid_ask(self, symbol: str, contract_id: str | None) -> tuple[float, float]: ...


class ExecutionService:
    """Routes a validated payload to the correct broker gateway."""

    def __init__(self, broker: BrokerClient) -> None:
        self._broker = broker

    def submit(self, payload: ValidatedOrderPayload) -> str:
        """Submit the order to the broker. Returns the broker-assigned order ref."""
        if payload.legs:
            return self._submit_combo(payload)
        return self._submit_single(payload)

    # ------------------------------------------------------------------
    def _submit_single(self, payload: ValidatedOrderPayload) -> str:
        order = {
            "action": payload.action.value,
            "asset_class": payload.asset_class.value,
            "symbol": payload.symbol,
            "quantity": payload.quantity,
            "order_type": payload.order_type.value,
            "limit_price": payload.limit_price,
            "stop_price": payload.stop_price,
            "contract_id": payload.contract_id,
            "right": payload.right.value if payload.right else None,
            "strike": payload.strike,
            "expiry": payload.expiry,
        }
        return self._broker.place_order(order)

    def _submit_combo(self, payload: ValidatedOrderPayload) -> str:
        if not payload.legs:
            raise ValueError("No legs on spread payload")
        legs = [
            {
                "action": leg.action.value,
                "right": leg.right.value,
                "strike": leg.strike,
                "quantity": leg.quantity,
                "symbol": payload.symbol,
            }
            for leg in payload.legs
        ]
        net_price = payload.limit_price or 0.0
        return self._broker.place_combo_order(legs, net_price)
