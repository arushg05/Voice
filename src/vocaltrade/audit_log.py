"""Audit log service — writes immutable order state transitions to the DB."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from vocaltrade.models import OrderState, ValidatedOrderPayload
from vocaltrade.db.models import OrderTransitionModel

class DBSession(Protocol):
    """Minimal SQLAlchemy session interface for easy mocking."""
    def add(self, obj: object) -> None: ...
    def commit(self) -> None: ...


class AuditLog:
    """Records every state transition immutably."""

    def __init__(self, session: DBSession) -> None:
        self._session = session

    def record(
        self,
        payload: ValidatedOrderPayload,
        state: OrderState,
        notes: str | None = None,
    ) -> OrderTransitionModel:
        now = datetime.now(timezone.utc)
        
        # Save to DB
        db_transition = OrderTransitionModel(
            order_id=payload.order_id or "UNKNOWN",
            state=state.value,
            payload_hash=payload.payload_hash(),
            payload_json=payload.model_dump_json(),
            created_at=now,
            notes=notes,
        )
        self._session.add(db_transition)
        self._session.commit()
        
        return db_transition

