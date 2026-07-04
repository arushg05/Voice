"""Technical indicator calculations — RSI, SMA, VWAP."""
from __future__ import annotations


class IndicatorEngine:

    @staticmethod
    def compute_rsi(closes: list[float], period: int = 14) -> float:
        """Wilder's RSI over the last *period* bars.

        Raises ``ValueError`` if there are not enough bars.
        """
        if len(closes) < period + 1:
            raise ValueError(
                f"Need at least {period + 1} closes to compute RSI({period}), "
                f"got {len(closes)}."
            )
        deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
        recent = deltas[-(period):]
        gains = [d for d in recent if d > 0]
        losses = [-d for d in recent if d < 0]
        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    @staticmethod
    def compute_sma(closes: list[float], period: int) -> float:
        if len(closes) < period:
            raise ValueError(f"Need at least {period} closes for SMA({period}).")
        return sum(closes[-period:]) / period

    @staticmethod
    def compute_vwap(closes: list[float], volumes: list[float]) -> float:
        if len(closes) != len(volumes):
            raise ValueError("closes and volumes must be the same length.")
        if not closes:
            raise ValueError("Cannot compute VWAP on empty series.")
        total_volume = sum(volumes)
        if total_volume == 0:
            raise ValueError("Total volume is zero.")
        return sum(c * v for c, v in zip(closes, volumes)) / total_volume
