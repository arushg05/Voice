import asyncio
from ib_insync import IB, util

def main():
    # Create the IB instance
    ib = IB()

    # The port 7497 is the default port for TWS Paper Trading.
    # We use clientId=1 (can be any positive integer)
    port = 7497
    
    print(f"Attempting to connect to TWS on port {port}...")
    
    try:
        import random
        ib.connect('127.0.0.1', port, clientId=random.randint(100, 200))
        
        print("\n✅ Connection Successful!")
        print("-" * 30)
        
        # Get account values
        account_values = ib.accountValues()
        
        if not account_values:
            print("Connected, but no account values found (are you fully logged in?)")
        else:
            print("Account Summary:")
            # Find and print some interesting values
            for av in account_values:
                if av.tag in ('NetLiquidation', 'TotalCashValue', 'AvailableFunds'):
                    print(f"{av.tag}: {av.value} {av.currency}")
        
        print("-" * 30)
                    
    except Exception as e:
        print("\n❌ Connection Failed!")
        print(f"Error: {e}")
        print("\nTroubleshooting tips:")
        print("1. Is TWS currently open and logged in?")
        print("2. Did you go to API -> Settings and enable 'Enable ActiveX and Socket Clients'?")
        print("3. Are you using Port 7497 (Paper) or 7496 (Live)?")
        
    finally:
        # Always disconnect cleanly
        if ib.isConnected():
            ib.disconnect()
            print("Disconnected from TWS.")

if __name__ == "__main__":
    main()
