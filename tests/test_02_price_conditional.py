"""Issue 02 — Basic Price Conditional Order.

Acceptance criteria:
- NLP can successfully parse simple price trigger intent (CROSS_ABOVE, TOUCH).
- Condition Service is scaffolded with Celery and Redis.
- Pushing a mock tick to Redis triggers the order routing when the condition is met.
- Maximum concurrent conditional orders limit (20) is enforced.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from vocaltrade.condition_service import CapacityError, ConditionService, MAX_CONCURRENT_CONDITIONS
from vocaltrade.models import (
    Action, AssetClass, OrderType, PriceTrigger, TriggerType, ValidatedOrderPayload,
)
from vocaltrade.parse_service import ParseService
from tests.conftest import make_llm


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_conditional_payload(
    symbol: str = "AAPL",
    trigger_type: TriggerType = TriggerType.CROSS_ABOVE,
    price: float = 150.0,
    order_id: str = "cond-test-001",
) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.EQUITY,
        symbol=symbol,
        quantity=100,
        order_type=OrderType.MARKET,
        price_trigger=PriceTrigger(trigger_type=trigger_type, price=price),
        order_id=order_id,
    )


def make_condition_service() -> tuple[ConditionService, MagicMock, MagicMock]:
    task_fn = MagicMock()
    redis = MagicMock()
    execute_fn = MagicMock(return_value="broker-ref")
    svc = ConditionService(task_fn=task_fn, redis_client=redis, execution_fn=execute_fn)
    return svc, task_fn, execute_fn


# ---------------------------------------------------------------------------
# AC: NLP parses price trigger intent
# ---------------------------------------------------------------------------

class TestParsePriceTrigger:

    def test_parse_cross_above_trigger(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "AAPL",
            "quantity": 100,
            "order_type": "MARKET",
            "price_trigger": {"trigger_type": "CROSS_ABOVE", "price": 150.0},
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy 100 Apple if price crosses above 150")
        assert payload.price_trigger is not None
        assert payload.price_trigger.trigger_type == TriggerType.CROSS_ABOVE
        assert payload.price_trigger.price == 150.0

    def test_parse_touch_trigger(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "AAPL",
            "quantity": 100,
            "order_type": "MARKET",
            "price_trigger": {"trigger_type": "TOUCH", "price": 148.0},
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy 100 Apple if price touches 148")
        assert payload.price_trigger.trigger_type == TriggerType.TOUCH

    def test_parse_cross_below_trigger(self):
        llm = make_llm({
            "action": "SELL",
            "asset_class": "EQUITY",
            "symbol": "MSFT",
            "quantity": 50,
            "order_type": "MARKET",
            "price_trigger": {"trigger_type": "CROSS_BELOW", "price": 300.0},
        })
        svc = ParseService(llm)
        payload = svc.parse("Sell 50 Microsoft if price drops below 300")
        assert payload.price_trigger.trigger_type == TriggerType.CROSS_BELOW


# ---------------------------------------------------------------------------
# AC: Condition Service registers orders and spawns Celery task
# ---------------------------------------------------------------------------

class TestConditionServiceRegistration:

    def test_register_spawns_task(self):
        svc, task_fn, _ = make_condition_service()
        payload = make_conditional_payload()
        svc.register(payload)
        task_fn.assert_called_once()
        task_arg = task_fn.call_args[0][0]
        assert "payload" in task_arg

    def test_register_increments_active_count(self):
        svc, _, _ = make_condition_service()
        assert svc.active_count == 0
        svc.register(make_conditional_payload(order_id="c1"))
        assert svc.active_count == 1
        svc.register(make_conditional_payload(order_id="c2"))
        assert svc.active_count == 2

    def test_register_returns_order_id(self):
        svc, _, _ = make_condition_service()
        order_id = svc.register(make_conditional_payload(order_id="my-order"))
        assert order_id == "my-order"


# ---------------------------------------------------------------------------
# AC: Mock tick triggers execution when condition is met
# ---------------------------------------------------------------------------

class TestConditionServiceTick:

    def test_cross_above_fires_when_price_meets_threshold(self):
        svc, _, execute_fn = make_condition_service()
        payload = make_conditional_payload(trigger_type=TriggerType.CROSS_ABOVE, price=150.0)
        svc.register(payload)
        triggered = svc.on_tick("AAPL", 151.0)
        assert len(triggered) == 1
        execute_fn.assert_called_once_with(payload)

    def test_cross_above_does_not_fire_when_price_below_threshold(self):
        svc, _, execute_fn = make_condition_service()
        payload = make_conditional_payload(trigger_type=TriggerType.CROSS_ABOVE, price=150.0)
        svc.register(payload)
        triggered = svc.on_tick("AAPL", 149.0)
        assert len(triggered) == 0
        execute_fn.assert_not_called()

    def test_touch_fires_on_exact_price(self):
        svc, _, execute_fn = make_condition_service()
        payload = make_conditional_payload(trigger_type=TriggerType.TOUCH, price=148.0)
        svc.register(payload)
        triggered = svc.on_tick("AAPL", 148.0)
        assert len(triggered) == 1

    def test_tick_for_wrong_symbol_does_not_fire(self):
        svc, _, execute_fn = make_condition_service()
        payload = make_conditional_payload(symbol="AAPL", trigger_type=TriggerType.CROSS_ABOVE, price=150.0)
        svc.register(payload)
        triggered = svc.on_tick("MSFT", 200.0)
        assert len(triggered) == 0

    def test_triggered_order_removed_from_active(self):
        svc, _, _ = make_condition_service()
        svc.register(make_conditional_payload(order_id="x1"))
        assert svc.active_count == 1
        svc.on_tick("AAPL", 200.0)
        assert svc.active_count == 0


# ---------------------------------------------------------------------------
# AC: Capacity limit enforced at 20 concurrent orders
# ---------------------------------------------------------------------------

class TestConditionServiceCapacity:

    def test_registers_up_to_20_orders(self):
        svc, _, _ = make_condition_service()
        for i in range(MAX_CONCURRENT_CONDITIONS):
            svc.register(make_conditional_payload(order_id=f"cap-{i}"))
        assert svc.active_count == MAX_CONCURRENT_CONDITIONS

    def test_21st_order_raises_capacity_error(self):
        svc, _, _ = make_condition_service()
        for i in range(MAX_CONCURRENT_CONDITIONS):
            svc.register(make_conditional_payload(order_id=f"cap-{i}"))
        with pytest.raises(CapacityError):
            svc.register(make_conditional_payload(order_id="overflow"))
