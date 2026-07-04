"""Confirmation window logic — 20-second HITL countdown with TTS readback."""
from __future__ import annotations

import time
from typing import Callable, Optional

from vocaltrade.models import ValidatedOrderPayload


class ConfirmationWindow:
    """Presents the parsed order and waits up to ``timeout_seconds`` for a decision.

    Parameters
    ----------
    tts_fn:
        Callable that speaks text aloud (mocked in tests).
    clock_fn:
        Callable returning current time in seconds (defaults to ``time.monotonic``);
        injectable for deterministic testing.
    timeout_seconds:
        How long to wait before auto-confirming (default: 20).
    """

    DEFAULT_TIMEOUT = 20

    def __init__(
        self,
        tts_fn: Callable[[str], None],
        clock_fn: Callable[[], float] = time.monotonic,
        timeout_seconds: int = DEFAULT_TIMEOUT,
    ) -> None:
        self._tts = tts_fn
        self._clock = clock_fn
        self._timeout = timeout_seconds

    def run(self, payload: ValidatedOrderPayload) -> bool:
        """Speak back the order and block until confirmed or timed out.

        Returns ``True`` if the order is confirmed (or timed out), ``False`` if
        explicitly cancelled.

        In production this would integrate with a UI callback; here we model the
        timeout path: if no explicit cancel is received within ``timeout_seconds``
        the order is confirmed automatically.
        """
        readback = self._build_readback(payload)
        self._tts(readback)
        deadline = self._clock() + self._timeout
        # Non-blocking loop — real UI would inject a cancel signal here.
        while self._clock() < deadline:
            time.sleep(0.05)
        return True  # timeout → confirm

    # ------------------------------------------------------------------
    def _build_readback(self, payload: ValidatedOrderPayload) -> str:
        parts = [
            f"{payload.action.value}",
            f"{payload.quantity} shares of {payload.symbol}",
            f"at {payload.order_type.value}",
        ]
        if payload.limit_price is not None:
            parts.append(f"limit {payload.limit_price}")
        return " ".join(parts)
