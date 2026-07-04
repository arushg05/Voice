"""Issue 03 — Dynamic Options Contract.

Acceptance criteria:
- NLP handles dynamic derivative terms gracefully.
- Backend lookup maps dynamic terms to explicit contract IDs.
- Automated refresh job updates the mapping DB at market open.
- Options contract executes correctly via the mocked Execution Service.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from vocaltrade.contract_resolver import ContractMappingJob, ContractResolver
from vocaltrade.execution_service import ExecutionService
from vocaltrade.models import (
    Action, AssetClass, ExpiryTerm, Moneyness, OptionRight, OrderType,
    ValidatedOrderPayload,
)
from vocaltrade.parse_service import ParseService
from tests.conftest import make_llm


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_options_db(contract_id: str = "AAPL231215C00150000") -> MagicMock:
    db = MagicMock()
    db.query_mapping.return_value = contract_id
    return db


def dynamic_options_payload(resolved: bool = False) -> ValidatedOrderPayload:
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.OPTIONS,
        symbol="AAPL",
        quantity=10,
        order_type=OrderType.MARKET,
        right=OptionRight.CALL,
        moneyness=Moneyness.ATM,
        expiry_term=ExpiryTerm.CURRENT,
        contract_id="AAPL231215C00150000" if resolved else None,
    )


# ---------------------------------------------------------------------------
# AC: NLP handles dynamic derivative terms
# ---------------------------------------------------------------------------

class TestParseOptions:

    def test_parse_atm_call_current_expiry(self):
        llm = make_llm({
            "action": "BUY",
            "asset_class": "OPTIONS",
            "symbol": "AAPL",
            "quantity": 10,
            "order_type": "MARKET",
            "right": "CALL",
            "moneyness": "ATM",
            "expiry_term": "CURRENT",
        })
        svc = ParseService(llm)
        payload = svc.parse("Buy 10 ATM calls of Apple current expiry")
        assert payload.asset_class == AssetClass.OPTIONS
        assert payload.moneyness == Moneyness.ATM
        assert payload.expiry_term == ExpiryTerm.CURRENT
        assert payload.right == OptionRight.CALL
        assert payload.contract_id is None  # not yet resolved

    def test_parse_itm_put_next_expiry(self):
        llm = make_llm({
            "action": "SELL",
            "asset_class": "OPTIONS",
            "symbol": "MSFT",
            "quantity": 5,
            "order_type": "LIMIT",
            "limit_price": 3.50,
            "right": "PUT",
            "moneyness": "ITM",
            "expiry_term": "NEXT",
        })
        svc = ParseService(llm)
        payload = svc.parse("Sell 5 ITM puts of Microsoft next expiry at 3.50 limit")
        assert payload.moneyness == Moneyness.ITM
        assert payload.expiry_term == ExpiryTerm.NEXT
        assert payload.right == OptionRight.PUT


# ---------------------------------------------------------------------------
# AC: ContractResolver maps dynamic terms to contract IDs
# ---------------------------------------------------------------------------

class TestContractResolver:

    def test_resolves_dynamic_terms_to_contract_id(self):
        db = make_options_db("AAPL231215C00150000")
        resolver = ContractResolver(db)
        payload = dynamic_options_payload(resolved=False)
        resolved = resolver.resolve(payload)
        assert resolved.contract_id == "AAPL231215C00150000"

    def test_queries_db_with_correct_args(self):
        db = make_options_db()
        resolver = ContractResolver(db)
        resolver.resolve(dynamic_options_payload(resolved=False))
        db.query_mapping.assert_called_once_with("AAPL", "CALL", "ATM", "CURRENT")

    def test_raises_lookup_error_when_no_mapping(self):
        db = MagicMock()
        db.query_mapping.return_value = None
        resolver = ContractResolver(db)
        with pytest.raises(LookupError):
            resolver.resolve(dynamic_options_payload(resolved=False))

    def test_skips_resolution_if_contract_id_already_set(self):
        db = make_options_db()
        resolver = ContractResolver(db)
        payload = dynamic_options_payload(resolved=True)
        result = resolver.resolve(payload)
        db.query_mapping.assert_not_called()
        assert result.contract_id == "AAPL231215C00150000"

    def test_equity_payload_passes_through_unchanged(self):
        db = MagicMock()
        resolver = ContractResolver(db)
        equity = ValidatedOrderPayload(
            action=Action.BUY, asset_class=AssetClass.EQUITY, symbol="AAPL",
            quantity=100, order_type=OrderType.MARKET,
        )
        result = resolver.resolve(equity)
        db.query_mapping.assert_not_called()
        assert result is equity


# ---------------------------------------------------------------------------
# AC: ContractMappingJob refreshes DB at market open
# ---------------------------------------------------------------------------

class TestContractMappingJob:

    def test_refresh_calls_broker_snapshot(self):
        db = MagicMock()
        snapshot_fn = MagicMock(return_value="AAPL231215C00150000")
        job = ContractMappingJob(db=db, broker_snapshot_fn=snapshot_fn)
        contract_id = job.refresh("AAPL", "CALL", "ATM", "CURRENT")
        snapshot_fn.assert_called_once_with("AAPL", "CALL", "ATM", "CURRENT")
        assert contract_id == "AAPL231215C00150000"

    def test_refresh_persists_to_db(self):
        db = MagicMock()
        snapshot_fn = MagicMock(return_value="AAPL231215C00150000")
        job = ContractMappingJob(db=db, broker_snapshot_fn=snapshot_fn)
        job.refresh("AAPL", "CALL", "ATM", "CURRENT")
        db.upsert_mapping.assert_called_once_with(
            "AAPL", "CALL", "ATM", "CURRENT", "AAPL231215C00150000"
        )


# ---------------------------------------------------------------------------
# AC: Resolved options payload executes correctly
# ---------------------------------------------------------------------------

class TestOptionsExecution:

    def test_options_order_submitted_with_contract_id(self, mock_broker):
        payload = dynamic_options_payload(resolved=True)
        svc = ExecutionService(mock_broker)
        svc.submit(payload)
        order_arg = mock_broker.place_order.call_args[0][0]
        assert order_arg["contract_id"] == "AAPL231215C00150000"
        assert order_arg["asset_class"] == "OPTIONS"
