# VocalTrade

A voice and text interface for turning trading instructions into structured orders. VocalTrade combines Whisper transcription, local LLM parsing, validation, a confirmation UI and an Interactive Brokers paper-account adapter.

The main engineering problem is separating **what the user said**, **what the system understood** and **what the user explicitly approved**. Parsed instructions are held for confirmation rather than immediately submitted.

**Status:** a local development prototype with paper-broker and mock execution paths. Important risk, reliability and authentication limitations remain; see the implementation limits below.

## Order workflow

```mermaid
flowchart TD
    A[Audio upload] --> W[Whisper transcription]
    T[Text instruction] --> P[Ollama parser and schema validation]
    W --> P
    P --> R[Risk-check stage when available]
    R --> Q[Pending order and WebSocket notification]
    Q --> U[Explicit user decision]
    U -->|Abort| X[Cancellation audit entry]
    U -->|Confirm plain order| B[IB paper adapter or mock fallback]
    U -->|Confirm conditional order| C[Celery and Redis condition service]
    C --> B
```

PostgreSQL records order-state transitions. Pending confirmations and connected WebSocket clients remain in the API process's memory.

## What is implemented

- Text and audio ingestion, including a 25 MB audio-upload cap and lazy Whisper loading.
- Ollama-backed extraction into structured trading payloads, with schema validation and bounded parser attempts.
- A browser review flow with explicit confirm/abort decisions and WebSocket updates.
- Separate plain-order and conditional-order routing.
- PostgreSQL audit records and Redis-backed conditional registration.
- An IB adapter restricted by code to known paper-account ports, with a mock fallback when the broker cannot be reached.

## Start here

| Component | Responsibility |
|---|---|
| [api/main.py](src/vocaltrade/api/main.py) | HTTP endpoints, pending orders, confirmation and routing |
| [models.py](src/vocaltrade/models.py) | Typed payloads and order states |
| [parse_service](src/vocaltrade/parse_service) | Parsing, retries and validation |
| [ollama_client.py](src/vocaltrade/parse_service/ollama_client.py) | Local model requests and JSON-schema compatibility handling |
| [stt_service.py](src/vocaltrade/stt_service.py) | Speech transcription |
| [risk_gate_service](src/vocaltrade/risk_gate_service) | Current margin/slippage checks |
| [execution_service](src/vocaltrade/execution_service) | Broker interface and paper adapter |
| [worker/tasks.py](src/vocaltrade/worker/tasks.py) | Conditional registration and tick-processing tasks |
| [audit_log.py](src/vocaltrade/audit_log.py) | Persistent state-transition records |
| [confirmation UI](src/vocaltrade/api/static/index.html) | Browser review surface |
| [tests](tests) | Parser, order, condition and risk-check test cases |

## Local setup

Prerequisites: **Python 3.11+**, Docker Compose for PostgreSQL/Redis, and a running Ollama installation with the configured model. Audio transcription also needs the runtime dependencies required by Whisper, including FFmpeg. Broker connectivity is optional for exploring the UI, but disconnected execution returns mocks rather than paper fills.

From a Python virtual environment:

```powershell
git clone https://github.com/arushg05/Voice.git
cd Voice
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

The supplied `.env.example` uses `qwen2.5:7b`. With Ollama installed, make that model available:

```powershell
ollama pull qwen2.5:7b
```

Start the development stack:

```powershell
./run_dev.ps1
```

The helper starts the Compose services, waits for PostgreSQL, applies migrations and launches the API/worker. Open **http://127.0.0.1:8000/static/index.html**. Database host port **5433** maps to PostgreSQL's container port 5432; Redis uses port 6379.

### Manual startup

From the repository root, with the virtual environment active:

```bash
docker compose up -d
alembic upgrade head
```

Run these in separate terminals:

```bash
uvicorn vocaltrade.api.main:app --host 127.0.0.1 --port 8000
```

```bash
celery -A vocaltrade.worker.celery_app worker --loglevel=info --pool=solo
```

Keep one API process: pending orders are not shared across processes or restored after a restart.

## Configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL audit database; see the development value in `.env.example` |
| `REDIS_URL` | Conditional-order state and worker configuration |
| `OLLAMA_BASE_URL` | Local inference endpoint, defaulting to port 11434 |
| `OLLAMA_MODEL` | Parser model; example configuration uses `qwen2.5:7b` |
| `WHISPER_MODEL` | Speech model; the example selects `large-v3`, while `base` is a smaller development option |
| `IB_GATEWAY_HOST` / `IB_GATEWAY_PORT` | Paper Gateway/TWS connection; adapter accepts ports 4002 or 7497 |
| `IB_CLIENT_ID` | Broker API client identifier |

## API contract

| Method | Endpoint | Behavior |
|---|---|---|
| POST | `/api/v1/order/text` | Accepts `{"transcript":"..."}` and returns a parsed payload awaiting confirmation |
| POST | `/api/v1/order/audio` | Accepts a multipart `file`, transcribes it and returns a pending payload |
| GET | `/api/v1/order/pending` | Returns in-memory pending orders |
| POST | `/api/v1/order/decision/{order_id}` | Accepts `{"decision":"confirm"}` or `{"decision":"abort"}` |
| GET | `/health` | API liveness response; does not establish readiness of every dependency |
| WebSocket | `/ws/orders` | Broadcasts pending payloads to connected review clients |

Confirmation routes work to the adapter or worker; it is not an acknowledgment of a completed fill. A `SUBMITTED` audit state is also not reliable proof that an order reached a broker because the current mock paths can use that state.

## Tests and interpretation

```bash
python -m pytest tests
```

The test suite includes scenarios for parsing, order types, conditions, risk checks and Ollama compatibility. Inspect individual fixtures to distinguish mocks from integrations. Passing a mocked scenario does not demonstrate broker connectivity, live market-data monitoring or correct real-world derivatives margin calculations.

## Implementation limits

These limits describe the current implementation; documentation changes do not repair them.

- **Local access only:** endpoints have no authentication. Anyone who can reach the API can submit and confirm instructions. Development Compose credentials are not deployment credentials.
- **Risk-stage availability:** API initialization can leave the risk gate unavailable; parsing can still proceed. The existing gate is not a fail-closed safety boundary.
- **Incomplete derivatives accounting:** the gate does not correctly account for option multipliers, spread legs or BUY/SELL differences. Broker margin and bid/ask helpers currently return mock values.
- **Mock/live ambiguity:** broker connection failure can produce `MOCK_IB_*` identifiers while the audit state is `SUBMITTED`. The combo-order method returns a generated identifier rather than placing a complete spread.
- **Incomplete condition feeds:** conditional registration exists, but the repository lacks a complete continuous market-data feed worker. Cross-asset and candle-close paths are not wired into that loop.
- **Trigger semantics:** `CROSS_ABOVE` and `CROSS_BELOW` currently behave as level checks, not true crossings. The extremely tight `TOUCH` tolerance is not a robust market-price trigger.
- **Pending state:** restart loses pending confirmations; multiple API workers do not share them.
- **Other known behavior:** RSI uses a simple average rather than Wilder smoothing, and asynchronous worker capacity errors are not returned directly to the original API caller.
- **Legacy confirmation code:** `confirmation_window.py` auto-confirms on timeout in an older path. The current API does not use that path; its tests remain separate from the explicit-confirmation UI.

**Stack:** Python, FastAPI, Pydantic, Whisper, Ollama, PostgreSQL, SQLAlchemy, Alembic, Redis, Celery, WebSockets, ib_insync.
