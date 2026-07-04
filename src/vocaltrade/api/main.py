"""VocalTrade Core API — parse, risk-check, confirm, execute."""
from __future__ import annotations

import asyncio
import os
import tempfile
import uuid
from pathlib import Path

from dotenv import load_dotenv

# Load env variables if .env exists (before any service reads them)
load_dotenv()

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from vocaltrade.audit_log import AuditLog
from vocaltrade.db.database import SessionLocal
from vocaltrade.models import OrderState, ValidatedOrderPayload
from vocaltrade.parse_service import ParseService
from vocaltrade.parse_service.ollama_client import OllamaLLMClient
from vocaltrade.risk_gate_service import MarginError, RiskGate
from vocaltrade.stt_service import STTService

app = FastAPI(title="VocalTrade Core API")

MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB upload cap

# ---------------------------------------------------------------------------
# Service initialization
# ---------------------------------------------------------------------------

try:
    llm_client = OllamaLLMClient()
    parse_service = ParseService(llm=llm_client)
except Exception as e:
    print(f"Warning: Failed to initialize OllamaLLMClient: {e}")
    parse_service = None

# Whisper model is lazy-loaded on first transcription (see STTService),
# so this no longer blocks API startup.
stt_service = STTService(use_mock=False)

try:
    from vocaltrade.execution_service.ib_adapter import IBAdapter
    risk_gate = RiskGate(IBAdapter())
except Exception as e:
    print(f"Warning: Failed to initialize RiskGate/IBAdapter: {e}")
    risk_gate = None

# ---------------------------------------------------------------------------
# Static UI + websocket order broadcast
# ---------------------------------------------------------------------------

static_dir = Path(__file__).parent / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

active_websockets: list[WebSocket] = []

# Orders parsed and risk-checked, awaiting an explicit user decision.
# NOTE: in-memory — single API process only.
pending_orders: dict[str, ValidatedOrderPayload] = {}


@app.websocket("/ws/orders")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_websockets.append(websocket)
    try:
        while True:
            # keep alive ping
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in active_websockets:
            active_websockets.remove(websocket)


async def broadcast_order(payload: ValidatedOrderPayload) -> None:
    dead: list[WebSocket] = []
    for ws in list(active_websockets):
        try:
            await ws.send_text(payload.model_dump_json())
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in active_websockets:
            active_websockets.remove(ws)


# ---------------------------------------------------------------------------
# Execution helpers
# ---------------------------------------------------------------------------

def _run_with_event_loop(fn, *args):
    """Run a sync fn in a fresh event loop (ib_insync needs one per thread)."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return fn(*args)
    finally:
        loop.close()
        asyncio.set_event_loop(None)


def execute_order_sync(payload: ValidatedOrderPayload) -> None:
    from vocaltrade.execution_service import ExecutionService
    from vocaltrade.execution_service.ib_adapter import IBAdapter

    db = SessionLocal()
    try:
        audit_log = AuditLog(db)
        try:
            adapter = IBAdapter()
            svc = ExecutionService(broker=adapter)
            order_id = svc.submit(payload)
            audit_log.record(payload, OrderState.SUBMITTED, notes=f"Broker Order ID: {order_id}")
            print(f"Execution successful! Order ID: {order_id}")
        except Exception as e:
            audit_log.record(payload, OrderState.REJECTED, notes=f"Execution Failed: {e}")
            print(f"Execution failed: {e}")
    finally:
        db.close()


def _is_conditional(payload: ValidatedOrderPayload) -> bool:
    return bool(payload.price_trigger or payload.indicator_trigger or payload.cross_asset_trigger)


async def process_parsed_payload(payload: ValidatedOrderPayload) -> ValidatedOrderPayload:
    """Audit + risk-check the order, then park it pending explicit confirmation.

    Execution only happens via POST /api/v1/order/decision/{order_id}.
    """
    if not payload.order_id:
        payload.order_id = str(uuid.uuid4())

    db = SessionLocal()
    try:
        audit_log = AuditLog(db)
        audit_log.record(payload, OrderState.PARSED)

        if risk_gate:
            try:
                payload = await asyncio.to_thread(_run_with_event_loop, risk_gate.check, payload)
                audit_log.record(payload, OrderState.RISK_CHECKED)
            except MarginError as e:
                audit_log.record(payload, OrderState.REJECTED, notes=str(e))
                raise ValueError(str(e))
    finally:
        db.close()

    # Park the order and notify the confirmation UI. No timeout — the order
    # waits until the user explicitly confirms or aborts.
    pending_orders[payload.order_id] = payload
    await broadcast_order(payload)
    return payload


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

class DecisionRequest(BaseModel):
    decision: str


class TranscriptRequest(BaseModel):
    transcript: str


@app.post("/api/v1/order/decision/{order_id}")
async def process_decision(order_id: str, request: DecisionRequest):
    decision = request.decision.lower()
    if decision not in ("confirm", "abort"):
        raise HTTPException(status_code=422, detail="decision must be 'confirm' or 'abort'")

    payload = pending_orders.pop(order_id, None)
    if payload is None:
        raise HTTPException(status_code=404, detail=f"No pending order with id {order_id}")

    db = SessionLocal()
    try:
        audit_log = AuditLog(db)
        if decision == "abort":
            audit_log.record(payload, OrderState.CANCELLED, notes="User aborted")
            return {"status": "cancelled", "order_id": order_id}

        audit_log.record(payload, OrderState.CONFIRMED)
    finally:
        db.close()

    if _is_conditional(payload):
        from vocaltrade.worker.tasks import process_conditional_order
        process_conditional_order.delay(payload.model_dump(mode="json"))
        return {"status": "confirmed", "routed": "conditional", "order_id": order_id}

    asyncio.create_task(asyncio.to_thread(_run_with_event_loop, execute_order_sync, payload))
    return {"status": "confirmed", "routed": "execution", "order_id": order_id}


@app.post("/api/v1/order/text", response_model=ValidatedOrderPayload)
async def process_text_order(request: TranscriptRequest):
    """Parse a text transcript and park the order pending confirmation."""
    if not parse_service:
        raise HTTPException(status_code=503, detail="ParseService not initialized (is Ollama running?)")

    try:
        payload = parse_service.parse(request.transcript)
        return await process_parsed_payload(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/order/audio", response_model=ValidatedOrderPayload)
async def process_audio_order(file: UploadFile = File(...)):
    """Transcribe an audio upload, parse it, and park the order pending confirmation."""
    if not parse_service:
        raise HTTPException(status_code=503, detail="ParseService not initialized (is Ollama running?)")

    tmp_path = None
    try:
        size = 0
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            tmp_path = tmp.name
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_AUDIO_BYTES:
                    raise HTTPException(status_code=413, detail="Audio file too large (25 MB max)")
                tmp.write(chunk)

        transcript = await asyncio.to_thread(stt_service.transcribe, tmp_path)
        payload = parse_service.parse(transcript)
        return await process_parsed_payload(payload)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        print(f"Audio order failed: {e}")
        raise HTTPException(status_code=500, detail="Internal error processing audio order")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.get("/api/v1/order/pending")
async def list_pending_orders():
    return {oid: p.model_dump(mode="json") for oid, p in pending_orders.items()}


@app.get("/health")
async def health_check():
    return {"status": "ok"}
