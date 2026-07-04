## What to build

Implement the asynchronous infrastructure required for condition monitoring. Set up a Celery worker pool and a Redis instance. Conditional orders should be placed into a background queue that evaluates triggers against mock market data ticks.

## Acceptance criteria

- [ ] Celery worker and Redis broker are configured and startable via CLI.
- [ ] A Celery task is created to wrap the existing `condition_service` logic.
- [ ] FastAPI routes conditional orders to the Celery queue instead of executing immediately.
- [ ] The Celery worker successfully consumes the task and monitors simulated Redis market ticks.
- [ ] Upon trigger condition met, the worker successfully invokes the `ExecutionService`.

## Blocked by

- 09-core-api-real-llm.md
