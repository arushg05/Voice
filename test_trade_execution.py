from vocaltrade.execution_service.ib_adapter import IBAdapter
import time

def test_paper_trade():
    print("Initializing IBAdapter...")
    adapter = IBAdapter()
    
    # Port 7497 is TWS paper trading
    adapter.port = 7497 
    
    order_dict = {
        "symbol": "AAPL",
        "action": "BUY",
        "quantity": 1,
        "order_type": "LIMIT",
        "limit_price": 50.00,  # Ridiculously low limit price so it doesn't accidentally fill
        "asset_class": "equity"
    }
    
    print(f"Placing order: {order_dict}")
    try:
        order_id = adapter.place_order(order_dict)
        print(f"\n✅ SUCCESS! Order placed with TWS.")
        print(f"Order ID: {order_id}")
        print("\nCheck your TWS application! You should see an active pending Limit order for AAPL.")
    except Exception as e:
        print(f"\n❌ FAILED to place order: {e}")
    finally:
        adapter.disconnect()

if __name__ == "__main__":
    test_paper_trade()
