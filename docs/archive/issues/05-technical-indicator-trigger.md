## Parent
[02-basic-price-conditional-order.md](file:///c:/Users/mailt/Documents/Voice/issues/02-basic-price-conditional-order.md)

## What to build
Expand the Condition Service to evaluate conditions based on technical indicators specifically on `CANDLE_CLOSE` (e.g., "Buy 100 Apple if RSI crosses above 70 on 5-min candle").

The pipeline extends as follows:
1. Condition Service processes incoming Redis `CANDLE_CLOSE` events.
2. It calculates technical indicators (RSI, SMA, VWAP) in real-time.
3. Execution is triggered only if the condition evaluates to true precisely at the candle close, avoiding false repainting intraday triggers.

## Acceptance criteria
- [ ] NLP accurately extracts the indicator type, time frame, and condition.
- [ ] Condition Service computes RSI, SMA, and VWAP on simulated candle data from Redis.
- [ ] Triggers only fire on explicit `CANDLE_CLOSE` signals, ignoring intra-candle wicks.

## Blocked by
- 02-basic-price-conditional-order
