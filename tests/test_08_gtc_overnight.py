"""Issue 08 — GTC Overnight Recalc.

Acceptance criteria:
- Celery Beat task triggers accurately at market open.
- System retrieves all active GTC orders from the PostgreSQL database.
- Validations run properly for gap tolerances against live open pricing.
- Orders breaching gap limits are safely aborted and logged.
"""
from __future__ import annotations

from unittest.mock import MagicMock, call

import pytest

from vocaltrade.gtc_recalc import GTCOrderRecord, GTCRecalcTask


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_db(orders: list[GTCOrderRecord] | None = None) -> MagicMock:
    db = MagicMock()
    db.get_active_gtc_orders.return_value = orders or []
    return db


def make_market(
    prev_close: float = 150.0,
    current_open: float = 150.0,
    liquid: bool = True,
) -> MagicMock:
    market = MagicMock()
    market.get_prev_close.return_value = prev_close
    market.get_current_open.return_value = current_open
    market.is_liquid.return_value = liquid
    return market


def make_order(symbol: str = "AAPL", trigger: float = 155.0) -> GTCOrderRecord:
    return GTCOrderRecord(order_id=f"gtc-{symbol}", symbol=symbol, trigger_price=trigger)


# ---------------------------------------------------------------------------
# AC: DB retrieval of active GTC orders
# ---------------------------------------------------------------------------

class TestGTCOrderRetrieval:

    def test_run_fetches_active_gtc_orders(self):
        db = make_db([make_order()])
        market = make_market()
        task = GTCRecalcTask(db=db, market_data=market)
        task.run()
        db.get_active_gtc_orders.assert_called_once()

    def test_run_with_no_orders_returns_empty_results(self):
        db = make_db([])
        market = make_market()
        task = GTCRecalcTask(db=db, market_data=market)
        results = task.run()
        assert results == []

    def test_run_returns_result_for_each_order(self):
        orders = [make_order("AAPL"), make_order("MSFT"), make_order("TSLA")]
        db = make_db(orders)
        market = make_market()
        task = GTCRecalcTask(db=db, market_data=market)
        results = task.run()
        assert len(results) == 3


# ---------------------------------------------------------------------------
# AC: Gap tolerance checks
# ---------------------------------------------------------------------------

class TestGTCGapTolerance:

    def test_order_within_gap_tolerance_not_cancelled(self):
        # 1% gap, 2% tolerance → OK
        db = make_db([make_order("AAPL")])
        market = make_market(prev_close=100.0, current_open=101.0)  # 1% gap
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        results = task.run()
        assert results[0].cancelled is False
        db.cancel_order.assert_not_called()

    def test_order_exceeding_gap_tolerance_is_cancelled(self):
        # 5% gap, 2% tolerance → cancel
        db = make_db([make_order("AAPL")])
        market = make_market(prev_close=100.0, current_open=105.0)  # 5% gap
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        results = task.run()
        assert results[0].cancelled is True
        call_args = db.cancel_order.call_args
        assert call_args[0][0] == "gtc-AAPL"
        assert isinstance(call_args[0][1], str)

    def test_cancel_reason_is_gap(self):
        db = make_db([make_order("AAPL")])
        market = make_market(prev_close=100.0, current_open=110.0)  # 10% gap
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        results = task.run()
        assert results[0].reason == "gap"

    def test_downward_gap_also_triggers_cancellation(self):
        db = make_db([make_order("AAPL")])
        market = make_market(prev_close=100.0, current_open=94.0)  # -6% gap
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        results = task.run()
        assert results[0].cancelled is True


# ---------------------------------------------------------------------------
# AC: Liquidity check
# ---------------------------------------------------------------------------

class TestGTCLiquidityCheck:

    def test_illiquid_symbol_is_cancelled(self):
        db = make_db([make_order("AAPL")])
        market = make_market(liquid=False)
        task = GTCRecalcTask(db=db, market_data=market)
        results = task.run()
        assert results[0].cancelled is True
        assert results[0].reason == "liquidity"

    def test_liquid_and_within_gap_not_cancelled(self):
        db = make_db([make_order("AAPL")])
        market = make_market(prev_close=100.0, current_open=100.5, liquid=True)
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        results = task.run()
        assert results[0].cancelled is False


# ---------------------------------------------------------------------------
# AC: Cancellation is logged
# ---------------------------------------------------------------------------

class TestGTCCancellationLog:

    def test_cancelled_orders_call_db_cancel(self):
        orders = [make_order("AAPL"), make_order("MSFT")]
        db = make_db(orders)
        # Both exceed gap
        market = make_market(prev_close=100.0, current_open=110.0)
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        task.run()
        assert db.cancel_order.call_count == 2

    def test_non_cancelled_orders_do_not_call_cancel(self):
        db = make_db([make_order("AAPL")])
        market = make_market(prev_close=100.0, current_open=100.1, liquid=True)
        task = GTCRecalcTask(db=db, market_data=market, gap_tolerance=0.02)
        task.run()
        db.cancel_order.assert_not_called()
