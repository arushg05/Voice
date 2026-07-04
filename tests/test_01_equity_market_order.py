"""Issue 01 — Simple Equity Market Order.

Acceptance criteria:
- NLP successfully outputs a strictly structured ValidatedOrderPayload.
- UI shows a 20-second countdown with TTS readback.
- Confirmed order hits the mocked ib_insync broker API successfully.
- All state transitions and payload hashes are logged to PostgreSQL.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock, call, patch

import pytest

from vocaltrade.audit_log import AuditLog
from vocaltrade.confirmation_window import ConfirmationWindow
from vocaltrade.execution_service import ExecutionService
from vocaltrade.models import (
    Action, AssetClass, OrderState, OrderType, ValidatedOrderPayload,
)
from vocaltrade.parse_service import ParseService
from tests.conftest import make_llm


# ---------------------------------------------------------------------------
# AC: NLP produces a correctly structured ValidatedOrderPayload
# ---------------------------------------------------------------------------

class TestParseService:

    def test_parse_simple_equity_market_order(self):
        """Transcript 'Buy 100 shares of Apple at market' → valid EQUITY MARKET payload."""
        llm = make_llm({
            "action": "BUY",
            "asset_class": "EQUITY",
            "symbol": "AAPL",
            "quantity": 100,
            "order_type": "MARKET",
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy 100 shares of Apple at market")

        assert payload.action == Action.BUY
        assert payload.asset_class == AssetClass.EQUITY
        assert payload.symbol == "AAPL"
        assert payload.quantity == 100
        assert payload.order_type == OrderType.MARKET

    def test_parse_calls_llm_with_transcript(self):
        """LLM.generate must be called with a prompt that includes the transcript."""
        transcript = "Sell 50 shares of Microsoft at market"
        llm = make_llm({
            "action": "SELL",
            "asset_class": "EQUITY",
            "symbol": "MSFT",
            "quantity": 50,
            "order_type": "MARKET",
        })
        svc = ParseService(llm)
        svc.parse(transcript)
        prompt_arg = llm.generate.call_args[0][0]
        assert transcript in prompt_arg

    def test_parse_raises_on_invalid_llm_json(self):
        """Non-JSON LLM response raises ValueError."""
        llm = MagicMock()
        llm.generate.return_value = "Sorry, I cannot help with that."
        svc = ParseService(llm)
        with pytest.raises(ValueError, match="non-JSON"):
            svc.parse("Buy 100 Apple")

    def test_payload_hash_is_deterministic(self, equity_market_payload):
        """Same payload → same hash (no randomness in the hash)."""
        h1 = equity_market_payload.payload_hash()
        h2 = equity_market_payload.payload_hash()
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex digest

    def test_payload_hash_changes_with_content(self, equity_market_payload):
        """Changing quantity changes the hash."""
        h1 = equity_market_payload.payload_hash()
        modified = equity_market_payload.model_copy(update={"quantity": 200})
        h2 = modified.payload_hash()
        assert h1 != h2


# ---------------------------------------------------------------------------
# AC: ConfirmationWindow — 20-second countdown + TTS readback
# ---------------------------------------------------------------------------

class TestConfirmationWindow:

    def test_tts_readback_is_called(self, equity_market_payload):
        """TTS function must be called with a non-empty readback string."""
        tts = MagicMock()
        # Inject a fast clock so the window expires immediately
        call_count = [0]
        def fast_clock():
            t = call_count[0] * 25  # jump 25 s on each call
            call_count[0] += 1
            return t

        win = ConfirmationWindow(tts_fn=tts, clock_fn=fast_clock, timeout_seconds=20)
        result = win.run(equity_market_payload)

        tts.assert_called_once()
        readback_text = tts.call_args[0][0]
        assert "AAPL" in readback_text
        assert "BUY" in readback_text

    def test_readback_includes_order_type(self, equity_market_payload):
        tts = MagicMock()
        call_count = [0]
        def fast_clock():
            t = call_count[0] * 25
            call_count[0] += 1
            return t

        win = ConfirmationWindow(tts_fn=tts, clock_fn=fast_clock, timeout_seconds=20)
        win.run(equity_market_payload)
        readback_text = tts.call_args[0][0]
        assert "MARKET" in readback_text

    def test_timeout_confirms_order(self, equity_market_payload):
        """After timeout the window returns True (confirmed)."""
        tts = MagicMock()
        call_count = [0]
        def fast_clock():
            t = call_count[0] * 25
            call_count[0] += 1
            return t

        win = ConfirmationWindow(tts_fn=tts, clock_fn=fast_clock, timeout_seconds=20)
        result = win.run(equity_market_payload)
        assert result is True


# ---------------------------------------------------------------------------
# AC: Execution — order hits the mocked broker
# ---------------------------------------------------------------------------

class TestExecutionService:

    def test_submit_equity_market_calls_broker_place_order(
        self, equity_market_payload, mock_broker
    ):
        svc = ExecutionService(mock_broker)
        ref = svc.submit(equity_market_payload)

        mock_broker.place_order.assert_called_once()
        order_arg = mock_broker.place_order.call_args[0][0]
        assert order_arg["action"] == "BUY"
        assert order_arg["symbol"] == "AAPL"
        assert order_arg["quantity"] == 100
        assert order_arg["order_type"] == "MARKET"
        assert ref == "broker-ref-001"

    def test_submit_returns_broker_ref(self, equity_market_payload, mock_broker):
        svc = ExecutionService(mock_broker)
        ref = svc.submit(equity_market_payload)
        assert isinstance(ref, str)
        assert len(ref) > 0


# ---------------------------------------------------------------------------
# AC: Audit log — state transitions written to DB
# ---------------------------------------------------------------------------

class TestAuditLog:

    def test_record_writes_to_session(self, equity_market_payload):
        session = MagicMock()
        log = AuditLog(session)
        transition = log.record(equity_market_payload, OrderState.PARSED)
    
        # Get the argument passed to add()
        session.add.assert_called_once()
        args, _ = session.add.call_args
        db_model = args[0]
        from vocaltrade.db.models import OrderTransitionModel
        assert isinstance(db_model, OrderTransitionModel)
        assert db_model.order_id == "test-001"
        assert db_model.state == OrderState.PARSED.value
        session.commit.assert_called_once()

    def test_transition_has_correct_state(self, equity_market_payload):
        session = MagicMock()
        log = AuditLog(session)
        transition = log.record(equity_market_payload, OrderState.SUBMITTED)
        assert transition.state == "SUBMITTED"

    def test_transition_payload_hash_matches(self, equity_market_payload):
        session = MagicMock()
        log = AuditLog(session)
        transition = log.record(equity_market_payload, OrderState.PARSED)
        assert transition.payload_hash == equity_market_payload.payload_hash()

    def test_transition_stores_payload_json(self, equity_market_payload):
        session = MagicMock()
        log = AuditLog(session)
        transition = log.record(equity_market_payload, OrderState.CONFIRMED)
        parsed = json.loads(transition.payload_json)
        assert parsed["symbol"] == "AAPL"

    def test_multiple_transitions_logged_independently(self, equity_market_payload):
        session = MagicMock()
        log = AuditLog(session)
        log.record(equity_market_payload, OrderState.PARSED)
        log.record(equity_market_payload, OrderState.CONFIRMED)
        log.record(equity_market_payload, OrderState.SUBMITTED)
        assert session.add.call_count == 3
        assert session.commit.call_count == 3
