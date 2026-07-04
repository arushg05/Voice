# VocalTrade — Handoff Prompt (remaining work only)

You are working on the VocalTrade repo (voice → LLM parse → risk check → **user confirmation** → IB paper-trade execution). A refactor is ALREADY COMPLETE in the working tree. Do NOT redo or "improve" it. Your job is only the remaining items below. Do not touch any file not listed. Do not change public function signatures. All existing tests in `tests/` must still pass.

## Context: what is already done (do not modify)

- `src/vocaltrade/api/main.py` — fully rewritten. Flow is now: parse → audit `PARSED` → risk check (thread + fresh event loop) → audit `RISK_CHECKED` → store payload in module-level `pending_orders: dict[str, ValidatedOrderPayload]` → websocket broadcast → return. **Nothing executes until** `POST /api/v1/order/decision/{order_id}` with body `{"decision": "confirm"}`: it pops from `pending_orders` (404 if absent), audits `CONFIRMED`, then routes — conditional orders (`price_trigger`/`indicator_trigger`/`cross_asset_trigger`) go to Celery `process_conditional_order.delay(payload.model_dump(mode="json"))`; plain orders run `execute_order_sync` via `asyncio.to_thread` inside `_run_with_event_loop`. `"abort"` audits `CANCELLED`. There is NO timeout anywhere. Also added: 25MB audio upload cap, temp-file cleanup in `finally`, `GET /api/v1/order/pending`, 503 when parse service is down.
- `src/vocaltrade/api/static/index.html` — countdown/auto-confirm removed; UI waits indefinitely; decision fetch errors are surfaced.
- `src/vocaltrade/execution_service/__init__.py` — single-order dict now includes `stop_price`, `right`, `strike`, `expiry`.
- `src/vocaltrade/execution_service/ib_adapter.py` — respects `IB_CLIENT_ID` env; OPTIONS contracts built from payload `strike/right/expiry` (raises `ValueError` if any missing); LIMIT requires `limit_price`; STOP requires `stop_price` (no 0.0 fallback). Port failsafe (4002/7497 only) unchanged.
- `src/vocaltrade/worker/tasks.py` — rewritten. `redis.from_url(REDIS_URL, decode_responses=True)`; `persist_condition` writes to hash `vocaltrade_active_conditions`; `monitor_market_ticks` first calls `_sync_conditions_from_redis()` which hydrates conditions registered by other worker processes (`condition_service.hydrate(order_id, payload)`) and removes ones deleted elsewhere (`condition_service.remove(order_id)`).
- `src/vocaltrade/condition_service/__init__.py` — added `hydrate()`, `remove()`, `active_ids`; order-id fallback is now `cond-<uuid12>`; `task_fn` receives `payload.model_dump(mode="json")`; removed the `unittest.mock` import.
- `src/vocaltrade/stt_service.py` — whisper model lazy-loads on first `transcribe()`; model name from `WHISPER_MODEL` env (default `large-v3`).
- `src/vocaltrade/models.py` — duplicate SQLAlchemy ORM classes (`OrderTransition`, `ContractMapping`, second `Base`) DELETED; the only ORM model is `vocaltrade.db.models.OrderTransitionModel` (matches the alembic migration). Dead imports removed here and in `audit_log.py` / `contract_resolver.py`.
- `src/vocaltrade/db/database.py` and `.env.example` — default Postgres port is **5433** (matches `docker-compose.yml` host mapping `5433:5432`). `.env.example` also gained `WHISPER_MODEL=large-v3` and `OLLAMA_BASE_URL=http://127.0.0.1:11434`.

## Task 1 — Fix `record_trade.py` (root)

Exact edits, nothing else:
1. Delete unused imports `wave` and `time` (top of file).
2. In `send_audio()`, the `ConnectionError` message ends with `"Is the FastAPI server running on port 8001?"` — replace with `f"Is the FastAPI server running on port {API_PORT}?"` (the `API_PORT` variable already exists).

## Task 2 — One-command local dev runner

Currently requires 5 terminals: docker (db+redis), Ollama, uvicorn, Celery worker, record script. Create exactly two files:

**`Procfile.dev`** (repo root):
```
api: uvicorn vocaltrade.api.main:app --host 127.0.0.1 --port 8000 --reload
worker: celery -A vocaltrade.worker.celery_app worker --loglevel=info --pool=solo
```
(`--pool=solo` is required — Celery's default prefork pool does not work on Windows. Bind API to 127.0.0.1, not 0.0.0.0 — the endpoints have no auth.)

**`run_dev.ps1`** (repo root), logic in this exact order:
1. `docker compose up -d` ; abort with a clear message if docker is unavailable.
2. Wait for Postgres: loop `docker compose exec db pg_isready -U vocaltrade` up to 30s.
3. Run `alembic upgrade head` (fail hard if it errors — the API needs the `order_transitions` table).
4. Check Ollama: GET `$env:OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`) `/api/tags`; if unreachable, print a WARNING that text/audio parsing will fail and to run `ollama serve` + `ollama pull qwen2.5:7b` — do NOT abort.
5. Print a note that IB Gateway/TWS paper (port 4002/7497) is optional; execution falls back to MOCK order ids without it.
6. Start both Procfile processes. Prefer `honcho start -f Procfile.dev` if `honcho` is on PATH (`pip install honcho`); otherwise fall back to `Start-Process` for the celery worker and run uvicorn in the foreground so Ctrl+C stops it.

Do not add anything else to the script (no venv creation, no pip installs, no ollama auto-start).

## Task 3 — Documentation cleanup (delete/replace stale docs)

The old docs describe behavior that no longer exists (auto-confirm timeout, executing straight after parse, port 5432, eager whisper load). Precisely:
1. **Delete** `meeting.md`.
2. **Move** `PRD.md` and the entire `issues/` folder into a new `docs/archive/` directory (they are historical planning artifacts, not current truth). Do not edit their contents.
3. **Create `README.md`** (repo root) containing ONLY current, verified facts:
   - Pipeline: audio/text → STT (whisper, lazy-loaded) → ParseService (Ollama, 3 attempts, JSON schema) → RiskGate (margin @ 20% notional, market→limit +1% slippage on derivatives) → audit log (Postgres) → **pending confirmation** (UI at `/static/index.html`, websocket `/ws/orders`) → on confirm: direct IB execution or Celery conditional monitoring.
   - Endpoints: `POST /api/v1/order/text`, `POST /api/v1/order/audio`, `POST /api/v1/order/decision/{order_id}` (`confirm`|`abort`), `GET /api/v1/order/pending`, `GET /health`.
   - Setup: `pip install -e .[dev]`, copy `.env.example` → `.env`, `./run_dev.ps1`. Postgres is on host port **5433**.
   - The "Known limitations & security notes" section below, copied verbatim.

### Known limitations & security notes (put in README; do NOT "fix" these without being asked)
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

## Task 4 — Verification (mandatory, in order)

1. `python -c "import vocaltrade.api.main"` succeeds with no services running (warnings are OK, tracebacks are not).
2. `python -m pytest tests/ -x -q` — every test passes. If a test fails, fix YOUR change, not the test, with one exception: if a test imports something you were told to delete, stop and report instead of guessing.
3. `python -m compileall src/ record_trade.py` — no syntax errors.
4. Confirm `record_trade.py` no longer contains the string `8001`, `import wave`, or `import time`.
5. Confirm `grep -r "OrderTransition[^M]" src/` returns nothing (duplicate ORM stayed deleted).

Constraints: no new dependencies except optional `honcho`; no renaming of existing env vars; do not reformat untouched files; do not add auth, logging frameworks, or type-checking configs — they were not requested.
