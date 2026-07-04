## Parent
[01-simple-equity-market-order.md](file:///c:/Users/mailt/Documents/Voice/issues/01-simple-equity-market-order.md)

## What to build
Implement strict pre-trade risk validations in the Risk Gate Service before any payload hits the Execution Service.

The pipeline extends as follows:
1. The Risk Gate intercepts the incoming execution payload.
2. It queries the broker API (IBKR/Breeze) for real-time margin availability. If margin is insufficient, the trade is rejected and logged.
3. If the order is a Market order for a derivative contract, the Risk Gate intercepts it and converts it to a Limit order with a 1.0% slippage buffer based on the current bid/ask spread.

## Acceptance criteria
- [ ] Risk Gate successfully parses incoming order payloads.
- [ ] Margin queries to broker APIs execute before the order is armed.
- [ ] Trades that breach margin limits are accurately blocked and user is notified/logged.
- [ ] Derivative Market orders are automatically converted to Limit + 1.0% orders.

## Blocked by
- 01-simple-equity-market-order
- 03-dynamic-options-contract
