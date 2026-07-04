"""Contract resolver — maps dynamic derivative terms to explicit contract IDs."""
from __future__ import annotations

from typing import Optional, Protocol

from vocaltrade.models import ValidatedOrderPayload


class ContractDB(Protocol):
    """Minimal DB session interface for ContractResolver."""
    def query_mapping(
        self,
        symbol: str,
        right: str,
        moneyness: str,
        expiry_term: str,
    ) -> Optional[str]: ...

    def upsert_mapping(
        self,
        symbol: str,
        right: str,
        moneyness: str,
        expiry_term: str,
        contract_id: str,
    ) -> None: ...


class ContractResolver:
    """Resolves dynamic option terms into explicit contract IDs."""

    def __init__(self, db: ContractDB) -> None:
        self._db = db

    def resolve(self, payload: ValidatedOrderPayload) -> ValidatedOrderPayload:
        """Return a copy of *payload* with ``contract_id`` populated.

        Raises ``LookupError`` if no mapping is found.
        """
        if payload.asset_class.value != "OPTIONS":
            return payload
        if payload.contract_id:
            return payload  # already resolved
        if not (payload.moneyness and payload.expiry_term and payload.right):
            raise ValueError("Cannot resolve: missing moneyness, expiry_term, or right.")

        contract_id = self._db.query_mapping(
            payload.symbol,
            payload.right.value,
            payload.moneyness.value,
            payload.expiry_term.value,
        )
        if not contract_id:
            raise LookupError(
                f"No contract mapping for {payload.symbol} "
                f"{payload.moneyness.value} {payload.right.value} {payload.expiry_term.value}"
            )
        return payload.model_copy(update={"contract_id": contract_id})


class ContractMappingJob:
    """Refreshes the derivative contract mapping table at market open."""

    def __init__(self, db: ContractDB, broker_snapshot_fn: any) -> None:
        self._db = db
        self._snapshot = broker_snapshot_fn

    def refresh(self, symbol: str, right: str, moneyness: str, expiry_term: str) -> str:
        """Fetch a fresh contract ID from the broker and persist it.

        Returns the contract_id that was stored.
        """
        contract_id = self._snapshot(symbol, right, moneyness, expiry_term)
        self._db.upsert_mapping(symbol, right, moneyness, expiry_term, contract_id)
        return contract_id
