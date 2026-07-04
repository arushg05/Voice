# VocalTrade LLM Context

## Architecture
- **Input**: Audio (`/api/v1/order/audio`) or Text (`/api/v1/order/text`).
- **STT**: Local Whisper model (`large-v3` by default, lazy-loaded).
- **Parser**: Local Ollama (`qwen2.5:7b`), enforces JSON schema. 3 attempts.
- **RiskGate**: Checks margin (20% of notional). Converts market to limit (+1% slippage for derivatives).
- **Audit**: PostgreSQL database logs order state transitions.
- **Confirmation**: Orders held in memory. UI at `/static/index.html`. WebSocket at `/ws/orders`. User must confirm or abort (`/api/v1/order/decision/{order_id}`).
- **Execution**: 
  - Plain orders: Direct IB Gateway execution (`IBAdapter.place_order`).
  - Conditional orders: Handed to Celery worker (`process_conditional_order.delay`). Redis stores active conditions.

## Tech Stack
- **API**: FastAPI (`uvicorn`)
- **Worker**: Celery + Redis
- **DB**: PostgreSQL (SQLAlchemy + Alembic)
- **Broker**: Interactive Brokers (IB Gateway / TWS on port 4002/7497)
- **AI**: Whisper (STT), Ollama (LLM)

## Project Structure
- `src/vocaltrade/api/main.py`: FastAPI endpoints, orchestrates parse -> risk -> audit -> pending.
- `src/vocaltrade/execution_service/ib_adapter.py`: IB execution logic. Mocks order IDs if IB unreachable.
- `src/vocaltrade/worker/`: Celery tasks for conditional orders (`tasks.py`).
- `src/vocaltrade/condition_service/`: Manages conditional order states in Redis.
- `src/vocaltrade/db/`: Database models and connection.
- `docs/archive/`: Stale documentation and historical PRDs.

## Rules & Limitations
- **No Auth**: API bound to `127.0.0.1`.
- **Single Process**: In-memory `pending_orders` limits `uvicorn` to 1 worker.
- **Conditionals**: `CROSS_ABOVE`/`CROSS_BELOW` are level triggers (`>=`/`<=`). `TOUCH` uses `abs(diff) < 1e-6`.
- **Market Data**: `on_tick_multi` and `on_candle_close` not used in prod (no live data feed yet).
- **RiskGate**: Ignores options multiplier (x100) and spread legs. Treats SELL like BUY.

## Setup
- `docker compose up -d` (Postgres on 5433, Redis on 6379).
- `alembic upgrade head`.
- `./run_dev.ps1` runs API and Celery worker.
- Relies entirely on local services. No external API keys.
