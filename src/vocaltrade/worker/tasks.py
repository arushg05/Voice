import json
import redis
from vocaltrade.worker.celery_app import app, REDIS_URL
from vocaltrade.condition_service import ConditionService
from vocaltrade.execution_service.ib_adapter import IBAdapter
from vocaltrade.execution_service import ExecutionService
from vocaltrade.models import ValidatedOrderPayload
from vocaltrade.db.database import SessionLocal
from vocaltrade.audit_log import AuditLog
from vocaltrade.models import OrderState

ACTIVE_CONDITIONS_KEY = "vocaltrade_active_conditions"

# Setup global services for the worker
redis_client = redis.from_url(REDIS_URL, decode_responses=True)

try:
    broker = IBAdapter()
    execution_service = ExecutionService(broker)
except Exception as e:
    print(f"Warning: Failed to initialize IBAdapter: {e}")
    execution_service = None


def persist_condition(task_data: dict):
    """Persist a registered condition to Redis so any worker process can see it."""
    order_id = task_data["order_id"]
    payload_json = task_data["payload"]
    redis_client.hset(ACTIVE_CONDITIONS_KEY, order_id, json.dumps(payload_json))


def execute_fn(payload: ValidatedOrderPayload) -> str:
    db = SessionLocal()
    try:
        audit_log = AuditLog(db)
        if execution_service:
            order_id = execution_service.submit(payload)
            audit_log.record(payload, OrderState.SUBMITTED, notes=f"Broker Order ID: {order_id}")
            return order_id

        print(f"MOCK EXECUTE: {payload.order_id}")
        audit_log.record(payload, OrderState.SUBMITTED, notes="Mock executed")
        return "mock_execute_id"
    except Exception as e:
        audit_log.record(payload, OrderState.REJECTED, notes=f"Execution Failed: {e}")
        print(f"Execution failed: {e}")
        return "error"
    finally:
        db.close()


condition_service = ConditionService(
    task_fn=persist_condition,
    redis_client=redis_client,
    execution_fn=execute_fn
)


def _sync_conditions_from_redis():
    """Hydrate the local ConditionService with conditions registered by other
    worker processes. Without this, a condition registered in worker A would
    never trigger on a tick handled by worker B."""
    stored = redis_client.hgetall(ACTIVE_CONDITIONS_KEY)
    for order_id, raw in stored.items():
        if order_id not in condition_service.active_ids:
            try:
                payload = ValidatedOrderPayload(**json.loads(raw))
                condition_service.hydrate(order_id, payload)
            except Exception as e:
                print(f"Warning: skipping corrupt stored condition {order_id}: {e}")
    # Drop local conditions that were triggered/removed by another worker
    for order_id in list(condition_service.active_ids):
        if order_id not in stored:
            condition_service.remove(order_id)


@app.task
def process_conditional_order(payload_dict: dict):
    """
    Task to receive a new conditional order and register it for monitoring.
    """
    payload = ValidatedOrderPayload(**payload_dict)
    order_id = condition_service.register(payload)
    return order_id


@app.task
def monitor_market_ticks(symbol: str, price: float):
    """
    Task called by a price feed listener (mocked here) to evaluate conditions.
    """
    _sync_conditions_from_redis()
    triggered_ids = condition_service.on_tick(symbol, price)

    # Cleanup redis active conditions
    for order_id in triggered_ids:
        redis_client.hdel(ACTIVE_CONDITIONS_KEY, order_id)

    return triggered_ids
