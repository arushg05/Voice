## Parent
[02-basic-price-conditional-order.md](file:///c:/Users/mailt/Documents/Voice/issues/02-basic-price-conditional-order.md)

## What to build
Add the capability for multi-leg cross-asset evaluations (e.g., "Buy Apple if SPY drops below 5100").

The pipeline extends as follows:
1. Condition Service is updated to concurrently subscribe to multiple asset tick/candle streams.
2. Evaluation logic is decoupled from the execution asset; an event on Asset B (SPY) triggers the execution order for Asset A (AAPL).

## Acceptance criteria
- [ ] NLP correctly parses source trigger asset vs destination execution asset.
- [ ] Condition Service handles multiplexed streams from Redis.
- [ ] Firing a trigger on one asset successfully dispatches the execution payload for the target asset.

## Blocked by
- 02-basic-price-conditional-order
