"""Issue 06 — Cross-Asset Trigger.

Acceptance criteria:
- NLP correctly parses source trigger asset vs destination execution asset.
- Condition Service handles multiplexed streams from Redis.
- Firing a trigger on one asset successfully dispatches the execution payload
  for the target asset.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from vocaltrade.condition_service import ConditionService
from vocaltrade.models import (
    Action, AssetClass, CrossAssetTrigger, OrderType, TriggerType, ValidatedOrderPayload,
)
from vocaltrade.parse_service import ParseService
from tests.conftest import make_llm


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_cross_asset_payload(
    execution_symbol: str = "AAPL",
    trigger_symbol: str = "SPY",
    trigger_type: TriggerType = TriggerType.CROSS_BELOW,
    trigger_price: float = 5100.0,
    order_id: str = "cross-001",
) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.EQUITY,
        symbol=execution_symbol,
        quantity=100,
        order_type=OrderType.MARKET,
        cross_asset_trigger=CrossAssetTrigger(
            trigger_symbol=trigger_symbol,
            trigger_type=trigger_type,
            price=trigger_price,
        ),
        order_id=order_id,
    )


def make_condition_service():
    task_fn = MagicMock()
    redis = MagicMock()
    execute_fn = MagicMock(return_value="broker-ref")
    svc = ConditionService(task_fn=task_fn, redis_client=redis, execution_fn=execute_fn)
    return svc, execute_fn


# ---------------------------------------------------------------------------
# AC: NLP separates trigger asset from execution asset
# ---------------------------------------------------------------------------

class TestParseCrossAsset:

    def test_parse_buy_aapl_if_spy_drops_below(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "AAPL",
            "quantity": 100,
            "order_type": "MARKET",
            "cross_asset_trigger": {
                "trigger_symbol": "SPY",
                "trigger_type": "CROSS_BELOW",
                "price": 5100.0,
            },
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy Apple if SPY drops below 5100")
        assert payload.symbol == "AAPL"
        assert payload.cross_asset_trigger is not None
        assert payload.cross_asset_trigger.trigger_symbol == "SPY"
        assert payload.cross_asset_trigger.trigger_type == TriggerType.CROSS_BELOW
        assert payload.cross_asset_trigger.price == 5100.0

    def test_trigger_symbol_differs_from_execution_symbol(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "TSLA",
            "quantity": 50,
            "order_type": "MARKET",
            "cross_asset_trigger": {
                "trigger_symbol": "QQQ",
                "trigger_type": "CROSS_ABOVE",
                "price": 450.0,
            },
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy Tesla if QQQ crosses above 450")
        assert payload.symbol != payload.cross_asset_trigger.trigger_symbol


# ---------------------------------------------------------------------------
# AC: Condition Service handles multiplexed streams
# ---------------------------------------------------------------------------

class TestCrossAssetConditionService:

    def test_spy_tick_below_threshold_triggers_aapl_execution(self):
        svc, execute_fn = make_condition_service()
        payload = make_cross_asset_payload(
            execution_symbol="AAPL",
            trigger_symbol="SPY",
            trigger_type=TriggerType.CROSS_BELOW,
            trigger_price=5100.0,
        )
        svc.register(payload)
        # SPY drops to 5090 — crosses below 5100
        triggered = svc.on_tick_multi({"SPY": 5090.0, "AAPL": 180.0})
        assert len(triggered) == 1
        execute_fn.assert_called_once_with(payload)

    def test_spy_above_threshold_does_not_trigger(self):
        svc, execute_fn = make_condition_service()
        payload = make_cross_asset_payload(trigger_type=TriggerType.CROSS_BELOW, trigger_price=5100.0)
        svc.register(payload)
        triggered = svc.on_tick_multi({"SPY": 5150.0})
        assert len(triggered) == 0
        execute_fn.assert_not_called()

    def test_execution_payload_is_for_target_asset(self):
        """The order dispatched must be for AAPL, not SPY."""
        svc, execute_fn = make_condition_service()
        payload = make_cross_asset_payload(
            execution_symbol="AAPL", trigger_symbol="SPY",
            trigger_type=TriggerType.CROSS_BELOW, trigger_price=5100.0,
        )
        svc.register(payload)
        svc.on_tick_multi({"SPY": 5000.0})
        dispatched_payload = execute_fn.call_args[0][0]
        assert dispatched_payload.symbol == "AAPL"

    def test_multiple_assets_monitored_simultaneously(self):
        svc, execute_fn = make_condition_service()
        # Register two cross-asset orders on different trigger assets
        p1 = make_cross_asset_payload(
            execution_symbol="AAPL", trigger_symbol="SPY",
            trigger_type=TriggerType.CROSS_BELOW, trigger_price=5100.0, order_id="c1"
        )
        p2 = make_cross_asset_payload(
            execution_symbol="TSLA", trigger_symbol="QQQ",
            trigger_type=TriggerType.CROSS_ABOVE, trigger_price=450.0, order_id="c2"
        )
        svc.register(p1)
        svc.register(p2)
        # Only SPY trigger fires
        triggered = svc.on_tick_multi({"SPY": 5000.0, "QQQ": 440.0})
        assert len(triggered) == 1
        assert triggered[0] == "c1"

    def test_triggered_cross_asset_order_removed_from_active(self):
        svc, _ = make_condition_service()
        payload = make_cross_asset_payload()
        svc.register(payload)
        assert svc.active_count == 1
        svc.on_tick_multi({"SPY": 5000.0})
        assert svc.active_count == 0
