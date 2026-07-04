## Parent
[01-simple-equity-market-order.md](file:///c:/Users/mailt/Documents/Voice/issues/01-simple-equity-market-order.md)

## What to build
Slice through the architecture to add the ability to execute simple price conditions (e.g., "Buy 100 shares of Apple if price crosses 150"). 

The pipeline extends as follows:
1. NLP parses the trigger condition.
2. FastAPI routes the conditional order to a new Condition Service (built with Celery + Redis).
3. The Condition Service subscribes to mock tick data in Redis.
4. When the mock tick breaches the price condition, the Condition Service triggers the execution.
5. The payload is sent through the Risk Gate to the Execution Service.

## Acceptance criteria
- [ ] Condition Service is scaffolded with Celery and Redis.
- [ ] NLP can successfully parse simple price trigger intent (like `CROSS_ABOVE`, `TOUCH`).
- [ ] Pushing a mock tick to Redis triggers the order routing when the condition is met.
- [ ] Maximum concurrent conditional orders limit (20) is enforced.

## Blocked by
- 01-simple-equity-market-order
