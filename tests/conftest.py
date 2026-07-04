"""Shared pytest fixtures."""
from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from vocaltrade.models import (
    Action, AssetClass, OrderType, ValidatedOrderPayload,
)


# ---------------------------------------------------------------------------
# Broker mock factory
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_broker():
    broker = MagicMock()
    broker.place_order.return_value = "broker-ref-001"
    broker.place_combo_order.return_value = "broker-combo-001"
    broker.get_margin_available.return_value = 100_000.0
    broker.get_bid_ask.return_value = (149.50, 150.50)
    return broker


# ---------------------------------------------------------------------------
# LLM mock factory
# ---------------------------------------------------------------------------

def make_llm(response_dict: dict[str, Any]) -> MagicMock:
    llm = MagicMock()
    llm.generate.return_value = json.dumps(response_dict)
    return llm


# ---------------------------------------------------------------------------
# Simple equity payload
# ---------------------------------------------------------------------------

@pytest.fixture
def equity_market_payload():
    return ValidatedOrderPayload(
        action=Action.BUY,
        asset_class=AssetClass.EQUITY,
        symbol="AAPL",
        quantity=100,
        order_type=OrderType.MARKET,
        order_id="test-001",
    )
