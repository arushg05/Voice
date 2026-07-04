## What to build

Implement a real broker gateway for the `ExecutionService` using `ib_insync`. When the API confirms an order, it should route the request to an Interactive Brokers Paper Trading account instead of the mock logger.

## Acceptance criteria

- [ ] A new broker adapter class implements the `BrokerClient` protocol using `ib_insync`.
- [ ] The adapter successfully connects to a local IB Gateway or TWS instance.
- [ ] `ExecutionService` uses the real adapter to submit order payloads.
- [ ] The broker returns a valid, real order reference ID.
- [ ] Failsafes prevent submission if paper trading mode is not explicitly verified.

## Blocked by

- 09-core-api-real-llm.md
