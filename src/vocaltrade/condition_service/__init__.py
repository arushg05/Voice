"""Condition service — Celery-backed conditional order management."""
from __future__ import annotations

import uuid
from typing import Any, Callable

from vocaltrade.models import TriggerType, ValidatedOrderPayload


class CapacityError(Exception):
    """Raised when the max concurrent conditional orders limit is reached."""


MAX_CONCURRENT_CONDITIONS = 20


class ConditionService:
    """Manages registration and evaluation of conditional orders.

    In production this spawns real Celery workers and subscribes to Redis.
    For testing, the task_fn is injected so we can assert it was called.
    """

    def __init__(
        self,
        task_fn: Callable[[dict[str, Any]], None],
        redis_client: Any,
        execution_fn: Callable[[ValidatedOrderPayload], str],
    ) -> None:
        self._task_fn = task_fn
        self._redis = redis_client
        self._execute = execution_fn
        self._active: dict[str, ValidatedOrderPayload] = {}

    # ------------------------------------------------------------------
    def register(self, payload: ValidatedOrderPayload) -> str:
        """Register a new conditional order. Returns the order_id.

        Raises ``CapacityError`` if 20 active orders already exist.
        """
        if len(self._active) >= MAX_CONCURRENT_CONDITIONS:
            raise CapacityError(
                f"Maximum concurrent conditional orders ({MAX_CONCURRENT_CONDITIONS}) reached."
            )
        order_id = payload.order_id or f"cond-{uuid.uuid4().hex[:12]}"
        self._active[order_id] = payload
        self._task_fn({"order_id": order_id, "payload": payload.model_dump(mode="json")})
        return order_id

    def hydrate(self, order_id: str, payload: ValidatedOrderPayload) -> None:
        """Load an already-registered condition (e.g. from Redis) without
        re-persisting it or enforcing the capacity limit."""
        self._active[order_id] = payload

    def remove(self, order_id: str) -> None:
        """Drop a condition that was cancelled or triggered elsewhere."""
        self._active.pop(order_id, None)

    def on_tick(self, symbol: str, price: float) -> list[str]:
        """Evaluate all registered conditions against a new tick price.

        Returns the list of order_ids that were triggered and executed.
        """
        triggered = []
        for order_id, payload in list(self._active.items()):
            if self._evaluate_price_trigger(payload, symbol, price):
                self._execute(payload)
                del self._active[order_id]
                triggered.append(order_id)
        return triggered

    def on_tick_multi(self, ticks: dict[str, float]) -> list[str]:
        """Evaluate conditions against a dict of {symbol: price} ticks.

        Supports cross-asset triggers where the trigger symbol differs from
        the execution symbol.
        """
        triggered = []
        for order_id, payload in list(self._active.items()):
            if payload.cross_asset_trigger:
                cat = payload.cross_asset_trigger
                if cat.trigger_symbol in ticks:
                    tick_price = ticks[cat.trigger_symbol]
                    if self._check_price_condition(cat.trigger_type, tick_price, cat.price):
                        self._execute(payload)
                        del self._active[order_id]
                        triggered.append(order_id)
            elif payload.price_trigger:
                if payload.symbol in ticks:
                    tick_price = ticks[payload.symbol]
                    if self._evaluate_price_trigger(payload, payload.symbol, tick_price):
                        self._execute(payload)
                        del self._active[order_id]
                        triggered.append(order_id)
        return triggered

    def on_candle_close(self, symbol: str, candles: list[dict[str, Any]]) -> list[str]:
        """Evaluate indicator-based triggers on CANDLE_CLOSE events only.

        Returns the list of order_ids triggered.
        """
        from vocaltrade.indicator_engine import IndicatorEngine
        triggered = []
        for order_id, payload in list(self._active.items()):
            if not payload.indicator_trigger:
                continue
            it = payload.indicator_trigger
            if payload.symbol != symbol:
                continue
            closes = [c["close"] for c in candles]
            if it.indicator.value == "RSI":
                value = IndicatorEngine.compute_rsi(closes, it.period)
            elif it.indicator.value == "SMA":
                value = IndicatorEngine.compute_sma(closes, it.period)
            elif it.indicator.value == "VWAP":
                volumes = [c["volume"] for c in candles]
                value = IndicatorEngine.compute_vwap(closes, volumes)
            else:
                continue

            if self._check_price_condition(it.trigger_type, value, it.threshold):
                self._execute(payload)
                del self._active[order_id]
                triggered.append(order_id)
        return triggered

    @property
    def active_count(self) -> int:
        return len(self._active)

    @property
    def active_ids(self) -> list[str]:
        return list(self._active.keys())

    # ------------------------------------------------------------------
    def _evaluate_price_trigger(
        self, payload: ValidatedOrderPayload, symbol: str, price: float
    ) -> bool:
        if not payload.price_trigger:
            return False
        if payload.symbol != symbol:
            return False
        return self._check_price_condition(
            payload.price_trigger.trigger_type, price, payload.price_trigger.price
        )

    @staticmethod
    def _check_price_condition(trigger_type: TriggerType, value: float, threshold: float) -> bool:
        if trigger_type == TriggerType.CROSS_ABOVE:
            return value >= threshold
        if trigger_type == TriggerType.CROSS_BELOW:
            return value <= threshold
        if trigger_type == TriggerType.TOUCH:
            return abs(value - threshold) < 1e-6
        return False
