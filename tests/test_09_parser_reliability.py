from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from vocaltrade.models import Action, AssetClass, OrderType
from vocaltrade.parse_service import ParseService, TranscriptNormalizer


VALID_EQUITY = {
    "action": "BUY",
    "asset_class": "EQUITY",
    "symbol": "AAPL",
    "quantity": 100,
    "order_type": "MARKET",
}


class TestTranscriptNormalizer:
    def test_equity_company_name_normalizes_to_symbol(self):
        normalized = TranscriptNormalizer().normalize("Buy 100 shares of Apple at market")

        assert "AAPL" in normalized.transcript
        assert "MARKET" in normalized.transcript
        assert "Apple alias normalized to AAPL" in normalized.hints

    def test_options_terms_are_normalized(self):
        normalized = TranscriptNormalizer().normalize("Buy 10 ATM calls of Apple current expiry")

        assert "AAPL" in normalized.transcript
        assert "ATM" in normalized.transcript
        assert "CALL" in normalized.transcript
        assert "CURRENT expiry" in normalized.transcript

    def test_cross_asset_symbols_are_preserved_separately(self):
        normalized = TranscriptNormalizer().normalize("Buy Apple if SPY drops below 5100")

        assert "AAPL" in normalized.transcript
        assert "SPY" in normalized.transcript
        assert "CROSS_BELOW" in normalized.transcript
        assert normalized.transcript.index("AAPL") < normalized.transcript.index("SPY")


class TestParseRetries:
    def test_retries_invalid_json_then_returns_valid_payload(self):
        llm = MagicMock()
        llm.generate.side_effect = ["not json", json.dumps(VALID_EQUITY)]
        svc = ParseService(llm)

        payload = svc.parse("Buy 100 shares of Apple at market")

        assert payload.symbol == "AAPL"
        assert llm.generate.call_count == 2
        retry_prompt = llm.generate.call_args_list[1].args[0]
        assert "Previous response: not json" in retry_prompt
        assert "Validation error:" in retry_prompt

    def test_retries_wrong_field_names_then_returns_valid_payload(self):
        llm = MagicMock()
        llm.generate.side_effect = [
            json.dumps({
                "action": "BUY",
                "asset_class": "EQUITY",
                "symbol": "AAPL",
                "quantity": 100,
                "orderType": "MARKET",
            }),
            json.dumps(VALID_EQUITY),
        ]
        svc = ParseService(llm)

        payload = svc.parse("Buy 100 shares of Apple at market")

        assert payload.action == Action.BUY
        assert payload.asset_class == AssetClass.EQUITY
        assert payload.order_type == OrderType.MARKET
        assert llm.generate.call_count == 2
        assert "snake_case" in llm.generate.call_args_list[1].args[0]

    def test_exhausted_retries_raise_value_error(self):
        llm = MagicMock()
        llm.generate.return_value = json.dumps({"symbol": "AAPL"})
        svc = ParseService(llm)

        with pytest.raises(ValueError, match="failed validation after 3 attempts"):
            svc.parse("Buy Apple")

        assert llm.generate.call_count == 3

    def test_schema_is_passed_to_llm(self):
        llm = MagicMock()
        llm.generate.return_value = json.dumps(VALID_EQUITY)
        svc = ParseService(llm)

        svc.parse("Buy 100 shares of Apple at market")

        schema = llm.generate.call_args.kwargs["schema"]
        assert schema["title"] == "ValidatedOrderPayload"
        assert "properties" in schema
