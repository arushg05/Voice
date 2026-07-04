"""Issue 05 — Technical Indicator Trigger.

Acceptance criteria:
- NLP accurately extracts indicator type, time frame, and condition.
- Condition Service computes RSI, SMA, VWAP on simulated candle data from Redis.
- Triggers only fire on explicit CANDLE_CLOSE signals, ignoring intra-candle wicks.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from vocaltrade.condition_service import ConditionService
from vocaltrade.indicator_engine import IndicatorEngine
from vocaltrade.models import (
    Action, AssetClass, IndicatorTrigger, IndicatorType, OrderType,
    TriggerType, ValidatedOrderPayload,
)
from vocaltrade.parse_service import ParseService
from tests.conftest import make_llm


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_indicator_payload(
    indicator: str = "RSI",
    period: int = 14,
    timeframe: int = 5,
    trigger_type: str = "CROSS_ABOVE",
    threshold: float = 70.0,
    symbol: str = "AAPL",
) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.EQUITY,
        symbol=symbol,
        quantity=100,
        order_type=OrderType.MARKET,
        indicator_trigger=IndicatorTrigger(
            indicator=IndicatorType(indicator),
            period=period,
            timeframe_minutes=timeframe,
            trigger_type=TriggerType(trigger_type),
            threshold=threshold,
        ),
        order_id=f"ind-{indicator}-{threshold}",
    )


def make_condition_service():
    task_fn = MagicMock()
    redis = MagicMock()
    execute_fn = MagicMock(return_value="broker-ref")
    svc = ConditionService(task_fn=task_fn, redis_client=redis, execution_fn=execute_fn)
    return svc, execute_fn


def make_candles(closes: list[float], volumes: list[float] | None = None) -> list[dict]:
    vols = volumes or [1_000_000.0] * len(closes)
    return [{"close": c, "volume": v} for c, v in zip(closes, vols)]


# ---------------------------------------------------------------------------
# AC: NLP extracts indicator trigger fields
# ---------------------------------------------------------------------------

class TestParseIndicatorTrigger:

    def test_parse_rsi_cross_above(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "AAPL",
            "quantity": 100,
            "order_type": "MARKET",
            "indicator_trigger": {
                "indicator": "RSI",
                "period": 14,
                "timeframe_minutes": 5,
                "trigger_type": "CROSS_ABOVE",
                "threshold": 70.0,
            },
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy 100 Apple if RSI crosses above 70 on 5-min candle")
        assert payload.indicator_trigger is not None
        assert payload.indicator_trigger.indicator == IndicatorType.RSI
        assert payload.indicator_trigger.period == 14
        assert payload.indicator_trigger.timeframe_minutes == 5
        assert payload.indicator_trigger.threshold == 70.0

    def test_parse_sma_cross_above(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "AAPL",
            "quantity": 100,
            "order_type": "MARKET",
            "indicator_trigger": {
                "indicator": "SMA",
                "period": 20,
                "timeframe_minutes": 15,
                "trigger_type": "CROSS_ABOVE",
                "threshold": 155.0,
            },
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy 100 Apple if 20-period SMA crosses 155 on 15-min candle")
        assert payload.indicator_trigger.indicator == IndicatorType.SMA

    def test_parse_vwap_cross_below(self):
        llm = make_llm({
            "action": "SELL",
            "asset_class": "EQUITY",
            "symbol": "TSLA",
            "quantity": 50,
            "order_type": "MARKET",
            "indicator_trigger": {
                "indicator": "VWAP",
                "period": 1,
                "timeframe_minutes": 60,
                "trigger_type": "CROSS_BELOW",
                "threshold": 200.0,
            },
        })
        svc = ParseService(llm)
        payload = svc.parse("Sell 50 Tesla if price crosses below VWAP on hourly candle")
        assert payload.indicator_trigger.indicator == IndicatorType.VWAP


# ---------------------------------------------------------------------------
# AC: IndicatorEngine computes RSI, SMA, VWAP correctly
# ---------------------------------------------------------------------------

class TestIndicatorEngine:

    def test_rsi_all_gains_returns_100(self):
        closes = list(range(100, 116))  # 15 closes, all rising
        rsi = IndicatorEngine.compute_rsi(closes, 14)
        assert rsi == 100.0

    def test_rsi_all_losses_returns_0(self):
        closes = list(range(115, 99, -1))  # 16 closes, all falling
        rsi = IndicatorEngine.compute_rsi(closes, 14)
        assert rsi == 0.0

    def test_rsi_mixed_values_in_range(self):
        import random
        random.seed(42)
        closes = [100.0 + random.uniform(-2, 2) for _ in range(20)]
        rsi = IndicatorEngine.compute_rsi(closes, 14)
        assert 0.0 <= rsi <= 100.0

    def test_rsi_raises_if_not_enough_data(self):
        with pytest.raises(ValueError):
            IndicatorEngine.compute_rsi([100, 101], 14)

    def test_sma_simple_average(self):
        closes = [10.0, 20.0, 30.0]
        assert IndicatorEngine.compute_sma(closes, 3) == 20.0

    def test_sma_uses_last_n_bars(self):
        closes = [5.0, 10.0, 20.0, 30.0]
        # SMA(3) of [10, 20, 30] = 20
        assert IndicatorEngine.compute_sma(closes, 3) == 20.0

    def test_vwap_weighted_average(self):
        closes = [10.0, 20.0]
        volumes = [100.0, 200.0]
        # (10*100 + 20*200) / 300 = 5000/300 ≈ 16.667
        expected = (10 * 100 + 20 * 200) / 300
        assert abs(IndicatorEngine.compute_vwap(closes, volumes) - expected) < 1e-9


# ---------------------------------------------------------------------------
# AC: Condition Service triggers only on CANDLE_CLOSE, not intra-candle ticks
# ---------------------------------------------------------------------------

class TestCandleCloseTrigger:

    def test_candle_close_fires_when_rsi_above_threshold(self):
        svc, execute_fn = make_condition_service()
        payload = make_indicator_payload(
            indicator="RSI", period=14, threshold=70.0, trigger_type="CROSS_ABOVE"
        )
        svc.register(payload)
        # Build 16 closes with all gains → RSI = 100 > 70
        candles = make_candles(list(range(100, 116)))
        triggered = svc.on_candle_close("AAPL", candles)
        assert len(triggered) == 1
        execute_fn.assert_called_once()

    def test_candle_close_does_not_fire_when_rsi_below_threshold(self):
        svc, execute_fn = make_condition_service()
        payload = make_indicator_payload(
            indicator="RSI", period=14, threshold=70.0, trigger_type="CROSS_ABOVE"
        )
        svc.register(payload)
        # All losses → RSI = 0 < 70
        candles = make_candles(list(range(115, 99, -1)))
        triggered = svc.on_candle_close("AAPL", candles)
        assert len(triggered) == 0
        execute_fn.assert_not_called()

    def test_candle_close_for_wrong_symbol_does_not_fire(self):
        svc, execute_fn = make_condition_service()
        payload = make_indicator_payload(symbol="AAPL")
        svc.register(payload)
        candles = make_candles(list(range(100, 116)))
        # Fire candle event for MSFT, not AAPL
        triggered = svc.on_candle_close("MSFT", candles)
        assert len(triggered) == 0

    def test_raw_price_tick_does_not_fire_indicator_trigger(self):
        """on_tick must never fire indicator-based conditions (CANDLE_CLOSE only)."""
        svc, execute_fn = make_condition_service()
        payload = make_indicator_payload(symbol="AAPL", threshold=70.0)
        svc.register(payload)
        # Even a sky-high tick price should not fire the indicator trigger
        triggered = svc.on_tick("AAPL", 99999.0)
        assert len(triggered) == 0
        execute_fn.assert_not_called()
