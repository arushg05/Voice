"""Issue 04 — Options Spread / Combo Order.

Acceptance criteria:
- NLP accurately structures a multi-leg spread payload.
- Execution Service correctly translates payload into a net-price Combo Order.
- No single-leg market orders are accidentally fired.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from vocaltrade.execution_service import ExecutionService
from vocaltrade.models import (
    Action, AssetClass, OptionRight, OrderType, SpreadLeg, ValidatedOrderPayload,
)
from vocaltrade.parse_service import ParseService
from tests.conftest import make_llm


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def bull_call_spread_payload(net_price: float = 2.00) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.OPTIONS,
        symbol="AAPL",
        quantity=1,
        order_type=OrderType.LIMIT,
        limit_price=net_price,
        legs=[
            SpreadLeg(action=Action.BUY, right=OptionRight.CALL, strike=150.0, quantity=1),
            SpreadLeg(action=Action.SELL, right=OptionRight.CALL, strike=155.0, quantity=1),
        ],
    )


# ---------------------------------------------------------------------------
# AC: NLP structures multi-leg spread payload
# ---------------------------------------------------------------------------

class TestParseSpread:

    def test_parse_bull_call_spread(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "OPTIONS",
            "symbol": "AAPL",
            "quantity": 1,
            "order_type": "LIMIT",
            "limit_price": 2.00,
            "legs": [
                {"action": "BUY", "right": "CALL", "strike": 150.0, "quantity": 1},
                {"action": "SELL", "right": "CALL", "strike": 155.0, "quantity": 1},
            ],
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy Apple bull call spread 150/155 at 2.00 limit")
        assert payload.legs is not None
        assert len(payload.legs) == 2
        assert payload.legs[0].action == Action.BUY
        assert payload.legs[0].strike == 150.0
        assert payload.legs[1].action == Action.SELL
        assert payload.legs[1].strike == 155.0
        assert payload.limit_price == 2.00

    def test_spread_payload_has_two_legs(self):
        payload = bull_call_spread_payload()
        assert len(payload.legs) == 2

    def test_legs_have_opposing_actions(self):
        payload = bull_call_spread_payload()
        actions = {leg.action for leg in payload.legs}
        assert Action.BUY in actions
        assert Action.SELL in actions


# ---------------------------------------------------------------------------
# AC: ExecutionService routes to combo order (not single-leg orders)
# ---------------------------------------------------------------------------

class TestComboExecution:

    def test_spread_calls_place_combo_order_not_place_order(self, mock_broker):
        payload = bull_call_spread_payload(net_price=2.00)
        svc = ExecutionService(mock_broker)
        svc.submit(payload)
        mock_broker.place_combo_order.assert_called_once()
        mock_broker.place_order.assert_not_called()

    def test_combo_order_passes_correct_net_price(self, mock_broker):
        payload = bull_call_spread_payload(net_price=2.00)
        svc = ExecutionService(mock_broker)
        svc.submit(payload)
        _, net_price = mock_broker.place_combo_order.call_args[0]
        assert net_price == 2.00

    def test_combo_legs_contain_both_strikes(self, mock_broker):
        payload = bull_call_spread_payload()
        svc = ExecutionService(mock_broker)
        svc.submit(payload)
        legs_arg, _ = mock_broker.place_combo_order.call_args[0]
        strikes = {leg["strike"] for leg in legs_arg}
        assert 150.0 in strikes
        assert 155.0 in strikes

    def test_single_leg_payload_does_not_use_combo(self, mock_broker):
        """Guard: a plain single-leg order must NEVER call place_combo_order."""
        single = ValidatedOrderPayload(
            action=Action.BUY,
            asset_class=AssetClass.EQUITY,
            symbol="AAPL",
            quantity=100,
            order_type=OrderType.MARKET,
        )
        svc = ExecutionService(mock_broker)
        svc.submit(single)
        mock_broker.place_combo_order.assert_not_called()
        mock_broker.place_order.assert_called_once()
