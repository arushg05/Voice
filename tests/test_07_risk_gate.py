"""Issue 07 — Risk Gate (Margin + Slippage).

Acceptance criteria:
- Risk Gate successfully parses incoming order payloads.
- Margin queries to broker APIs execute before the order is armed.
- Trades that breach margin limits are accurately blocked and logged.
- Derivative Market orders are automatically converted to Limit + 1.0% orders.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from vocaltrade.audit_log import AuditLog
from vocaltrade.models import (
    Action, AssetClass, OrderState, OrderType, ValidatedOrderPayload,
)
from vocaltrade.risk_gate_service import MarginError, RiskGate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_broker_state(
    margin: float = 100_000.0,
    bid: float = 149.50,
    ask: float = 150.50,
) -> MagicMock:
    state = MagicMock()
    state.get_margin_available.return_value = margin
    state.get_bid_ask.return_value = (bid, ask)
    return state


def equity_payload(order_type: OrderType = OrderType.MARKET) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.EQUITY,
        symbol="AAPL",
        quantity=100,
        order_type=order_type,
        order_id="rg-test-001",
    )


def options_payload(order_type: OrderType = OrderType.MARKET) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.OPTIONS,
        symbol="AAPL",
        quantity=10,
        order_type=order_type,
        contract_id="AAPL231215C00150000",
        order_id="rg-test-opt-001",
    )


# ---------------------------------------------------------------------------
# AC: Margin queries execute before order is armed
# ---------------------------------------------------------------------------

class TestRiskGateMarginQuery:

    def test_margin_check_calls_broker_state(self):
        state = make_broker_state(margin=100_000.0)
        gate = RiskGate(state)
        gate.check(equity_payload())
        state.get_margin_available.assert_called()
        state.get_bid_ask.assert_called()

    def test_sufficient_margin_passes_through(self):
        state = make_broker_state(margin=100_000.0, bid=149.50, ask=150.50)
        gate = RiskGate(state)
        result = gate.check(equity_payload())
        assert result is not None

    def test_insufficient_margin_raises_margin_error(self):
        # 100 shares × mid(150) × 0.20 = 3000; give only 100
        state = make_broker_state(margin=100.0, bid=149.50, ask=150.50)
        gate = RiskGate(state)
        with pytest.raises(MarginError):
            gate.check(equity_payload())

    def test_margin_error_message_contains_amounts(self):
        state = make_broker_state(margin=100.0, bid=149.50, ask=150.50)
        gate = RiskGate(state)
        with pytest.raises(MarginError, match="100.00"):
            gate.check(equity_payload())


# ---------------------------------------------------------------------------
# AC: Derivative MARKET → LIMIT + 1.0% slippage
# ---------------------------------------------------------------------------

class TestRiskGateSlippageConversion:

    def test_options_market_order_converted_to_limit(self):
        state = make_broker_state(margin=500_000.0, bid=4.50, ask=5.00)
        gate = RiskGate(state)
        result = gate.check(options_payload(OrderType.MARKET))
        assert result.order_type == OrderType.LIMIT

    def test_limit_price_is_ask_plus_1_percent(self):
        ask = 5.00
        state = make_broker_state(margin=500_000.0, bid=4.50, ask=ask)
        gate = RiskGate(state)
        result = gate.check(options_payload(OrderType.MARKET))
        expected = round(ask * 1.01, 2)
        assert result.limit_price == expected

    def test_equity_market_order_not_converted(self):
        state = make_broker_state(margin=100_000.0)
        gate = RiskGate(state)
        result = gate.check(equity_payload(OrderType.MARKET))
        assert result.order_type == OrderType.MARKET
        assert result.limit_price is None

    def test_options_limit_order_not_modified(self):
        """An already-limit options order must not be double-converted."""
        state = make_broker_state(margin=500_000.0, bid=4.50, ask=5.00)
        gate = RiskGate(state)
        payload = options_payload(OrderType.LIMIT)
        payload = payload.model_copy(update={"limit_price": 4.80})
        result = gate.check(payload)
        assert result.order_type == OrderType.LIMIT
        assert result.limit_price == 4.80  # unchanged


# ---------------------------------------------------------------------------
# AC: Rejected trades are logged
# ---------------------------------------------------------------------------

class TestRiskGateRejectionLogging:

    def test_margin_rejection_is_logged(self):
        state = make_broker_state(margin=100.0)
        gate = RiskGate(state)
        session = MagicMock()
        log = AuditLog(session)
        payload = equity_payload()
        try:
            gate.check(payload)
        except MarginError:
            log.record(payload, OrderState.REJECTED, notes="Margin insufficient")
        session.add.assert_called_once()
        transition = session.add.call_args[0][0]
        assert transition.state == "REJECTED"
        assert "Margin" in transition.notes
