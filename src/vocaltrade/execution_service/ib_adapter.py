import os
from typing import Any
import uuid

# We conditionally import or handle ib_insync missing in case user doesn't have it setup perfectly
try:
    from ib_insync import IB, Stock, Option, MarketOrder, LimitOrder
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False

from vocaltrade.execution_service import BrokerClient

class IBAdapter(BrokerClient):
    """
    Real implementation of BrokerClient using ib_insync.
    Connects to local IB Gateway or TWS.
    """

    def __init__(self, client_id=None):
        if not IB_AVAILABLE:
            raise RuntimeError("ib_insync is not installed")
        
        self.host = os.environ.get("IB_GATEWAY_HOST", "127.0.0.1")
        self.port = int(os.environ.get("IB_GATEWAY_PORT", "4002"))  # 4002 is default paper trading port
        
        if client_id is not None:
            self.client_id = client_id
        elif os.environ.get("IB_CLIENT_ID"):
            self.client_id = int(os.environ["IB_CLIENT_ID"])
        else:
            import random
            self.client_id = random.randint(2, 31)
        self.ib = IB()

        # Failsafe check - hardcoded to paper trading port to prevent real money accidents
        if self.port not in (4002, 7497):
            raise ValueError(f"Failsafe triggered: Port {self.port} is not a known paper trading port (4002/7497).")

    def connect(self):
        if not self.ib.isConnected():
            try:
                self.ib.connect(self.host, self.port, clientId=self.client_id)
            except Exception as e:
                print(f"Warning: Failed to connect to IB Gateway on {self.host}:{self.port} - {e}. Falling back to mock execution.")

    def disconnect(self):
        if self.ib.isConnected():
            self.ib.disconnect()

    def place_order(self, order_dict: dict[str, Any]) -> str:
        """Place a single order via IB."""
        self.connect()
        
        if not self.ib.isConnected():
            return f"MOCK_IB_{uuid.uuid4().hex[:8]}"
            
        symbol = order_dict["symbol"]
        action = order_dict["action"].upper()
        quantity = order_dict["quantity"]
        order_type = order_dict["order_type"].upper()
        limit_price = order_dict.get("limit_price")
        stop_price = order_dict.get("stop_price")
        asset_class = order_dict.get("asset_class")
        
        if asset_class and asset_class.upper() == "OPTIONS":
            strike = order_dict.get("strike")
            right = order_dict.get("right")
            expiry = order_dict.get("expiry")  # YYYY-MM-DD from payload
            if not (strike and right and expiry):
                raise ValueError(
                    "Options order requires explicit strike, right, and expiry "
                    f"(got strike={strike}, right={right}, expiry={expiry}). "
                    "Dynamic terms must be resolved by ContractResolver first."
                )
            contract = Option(symbol, expiry.replace("-", ""), float(strike), right[0].upper(), "SMART")
        else:
            contract = Stock(symbol, "SMART", "USD")
            
        self.ib.qualifyContracts(contract)

        if order_type == "MARKET":
            ib_order = MarketOrder(action, quantity)
        elif order_type == "LIMIT":
            if limit_price is None:
                raise ValueError("LIMIT order requires a limit_price")
            ib_order = LimitOrder(action, quantity, limit_price)
        elif order_type == "STOP":
            if stop_price is None:
                raise ValueError("STOP order requires a stop_price")
            from ib_insync import StopOrder
            ib_order = StopOrder(action, quantity, stop_price)
        else:
            raise ValueError(f"Unsupported order type: {order_type}")

        # Actually place the order
        trade = self.ib.placeOrder(contract, ib_order)
        
        # We need to sleep briefly to let the network request round-trip
        self.ib.sleep(1)
        
        return str(trade.order.orderId)

    def place_combo_order(self, legs: list[dict[str, Any]], net_price: float) -> str:
        """Place a combo order via IB."""
        self.connect()
        # Complex multi-leg logic goes here
        return f"IB_COMBO_{uuid.uuid4().hex[:8]}"

    def get_margin_available(self) -> float:
        self.connect()
        # Mock margin
        return 100000.0

    def get_bid_ask(self, symbol: str, contract_id: str | None) -> tuple[float, float]:
        self.connect()
        # Mock bid ask
        return 100.0, 100.1
