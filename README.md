# VocalTrade

VocalTrade processes audio or text through STT (Whisper, lazy-loaded), ParseService (Ollama, three attempts, JSON schema), RiskGate (margin at 20% of notional and market-to-limit conversion with 1% slippage on derivatives), and a PostgreSQL audit log. Orders then wait for user confirmation through the UI at `/static/index.html` and websocket at `/ws/orders`. On confirmation, plain orders execute directly through IB, while conditional orders are monitored through Celery.

## Endpoints

- `POST /api/v1/order/text`
- `POST /api/v1/order/audio`
- `POST /api/v1/order/decision/{order_id}` with `confirm` or `abort`
- `GET /api/v1/order/pending`
- `GET /health`

## Setup

```powershell
pip install -e .[dev]
Copy-Item .env.example .env
./run_dev.ps1
```

Postgres is available on host port **5433**.

## Known limitations & security notes

- **No authentication on any endpoint** — anyone who can reach the API can submit and confirm orders. Keep it bound to 127.0.0.1.
- `pending_orders` and websocket list are in-memory → run exactly one uvicorn process (no `--workers N`).
- When IB Gateway is unreachable, `IBAdapter.place_order` returns a `MOCK_IB_*` id and the audit log records state `SUBMITTED` — audit trail does not distinguish mock from real fills.
- `CROSS_ABOVE`/`CROSS_BELOW` are level triggers (`>=`/`<=`), not true crossings (no previous-tick state); `TOUCH` uses `abs(diff) < 1e-6` and will effectively never fire on real ticks. Tests encode these semantics — changing them breaks `tests/test_02` / `test_06`.
- `on_tick_multi` (cross-asset) and `on_candle_close` (indicator) are never called in production — there is no market-data feed worker yet (was issue 14).
- `RiskGate` ignores the ×100 options multiplier, spread legs, and treats SELL like BUY.
- `IndicatorEngine.compute_rsi` is a simple average, not true Wilder smoothing, despite the docstring.
- `CapacityError` raised inside the Celery task is invisible to the API caller (fire-and-forget `.delay`).
- `ConfirmationWindow` (`confirmation_window.py`) is legacy: it auto-confirms on timeout and is NOT used by the API anymore. It is kept only because `tests/test_01_equity_market_order.py` covers it. Do not delete or change its behavior.
- Dev credentials (`vocaltrade:vocalpassword`) are hardcoded in `docker-compose.yml` / `.env.example` — fine locally, never deploy as-is.
