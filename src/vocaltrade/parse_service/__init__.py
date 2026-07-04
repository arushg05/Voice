"""NLP parse service using an Ollama-backed LLM to produce ValidatedOrderPayload."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import ValidationError

from vocaltrade.models import (
    Action, AssetClass, ExpiryTerm, IndicatorType, Moneyness, OptionRight,
    OrderType, TriggerType, ValidatedOrderPayload,
)


class LLMClient(Protocol):
    """Minimal interface expected from the parser LLM client."""
    def generate(self, prompt: str, schema: dict[str, Any] | None = None) -> str: ...


@dataclass(frozen=True)
class NormalizedTranscript:
    transcript: str
    hints: tuple[str, ...] = ()


class TranscriptNormalizer:
    """Deterministic cleanup before the transcript reaches the LLM."""

    _REPLACEMENTS: tuple[tuple[str, str, str], ...] = (
        (r"\bapple(?:\s+inc\.?)?\b", "AAPL", "Apple alias normalized to AAPL"),
        (r"\bmicrosoft(?:\s+corp(?:oration)?\.?)?\b", "MSFT", "Microsoft alias normalized to MSFT"),
        (r"\btesla(?:\s+inc\.?)?\b", "TSLA", "Tesla alias normalized to TSLA"),
        (r"\bspy\b", "SPY", "SPY symbol preserved"),
        (r"\bqqq\b", "QQQ", "QQQ symbol preserved"),
        (r"\bat\s+market\b", "MARKET", "Market order phrase normalized"),
        (r"\bmarket\b", "MARKET", "Order type MARKET normalized"),
        (r"\blimit\b", "LIMIT", "Order type LIMIT normalized"),
        (r"\bstop\b", "STOP", "Order type STOP normalized"),
        (r"\bcalls?\b", "CALL", "Option right CALL normalized"),
        (r"\bputs?\b", "PUT", "Option right PUT normalized"),
        (r"\bat[-\s]?the[-\s]?money\b", "ATM", "Moneyness ATM normalized"),
        (r"\bin[-\s]?the[-\s]?money\b", "ITM", "Moneyness ITM normalized"),
        (r"\bout[-\s]?of[-\s]?the[-\s]?money\b", "OTM", "Moneyness OTM normalized"),
        (r"\bcurrent\s+expir(?:y|ation)\b", "CURRENT expiry", "Current expiry normalized"),
        (r"\bnext\s+expir(?:y|ation)\b", "NEXT expiry", "Next expiry normalized"),
        (r"\bcross(?:es|ing)?\s+above\b", "CROSS_ABOVE", "Trigger CROSS_ABOVE normalized"),
        (r"\bbreaks?\s+above\b", "CROSS_ABOVE", "Trigger CROSS_ABOVE normalized"),
        (r"\bdrops?\s+below\b", "CROSS_BELOW", "Trigger CROSS_BELOW normalized"),
        (r"\bcross(?:es|ing)?\s+below\b", "CROSS_BELOW", "Trigger CROSS_BELOW normalized"),
        (r"\btouches\b", "TOUCH", "Trigger TOUCH normalized"),
    )

    def normalize(self, transcript: str) -> NormalizedTranscript:
        normalized = transcript
        hints: list[str] = []
        for pattern, replacement, hint in self._REPLACEMENTS:
            normalized, count = re.subn(pattern, replacement, normalized, flags=re.IGNORECASE)
            if count:
                hints.append(hint)
        return NormalizedTranscript(transcript=normalized, hints=tuple(dict.fromkeys(hints)))


class ParseService:
    """Converts a raw transcript string into a ValidatedOrderPayload.

    In production, ``llm`` is a real Ollama client. In tests it is mocked.
    """

    SYSTEM_PROMPT = (
        "You are a financial order parser. Given a trader's voice transcript, "
        "extract the order details into a JSON object that validates against the "
        "ValidatedOrderPayload schema.\n\n"
        "Output rules:\n"
        "1. Output ONLY raw JSON. No markdown, explanations, comments, or schema definitions.\n"
        "2. Use snake_case field names exactly as defined by ValidatedOrderPayload.\n"
        "3. Omit fields that are unknown, null, or not mentioned.\n"
        "4. Never invent missing critical values such as action, symbol, quantity, or order_type.\n\n"
        "Required fields:\n"
        '- "action": "BUY" or "SELL"\n'
        '- "asset_class": "EQUITY", "OPTIONS", or "FUTURES"\n'
        '- "symbol": string (e.g. "AAPL")\n'
        '- "quantity": integer\n'
        '- "order_type": "MARKET", "LIMIT", or "STOP"\n\n'
        "Optional fields (only include if mentioned):\n"
        '- "limit_price": float (e.g. if they say "at a limit of $35", this is 35.0)\n'
        '- "stop_price": float (e.g. if they say "with a stop at $130", this is 130.0)\n'
        '- "right": "CALL" or "PUT"\n'
        '- "strike": float\n'
        '- "expiry_term": "CURRENT" or "NEXT"\n'
        '- "moneyness": "ATM", "ITM", or "OTM"\n'
        '- "price_trigger": {"trigger_type": "CROSS_ABOVE"|"CROSS_BELOW"|"TOUCH", "price": float}\n'
        '- "indicator_trigger": {"indicator": "RSI"|"SMA"|"VWAP", "period": int, "timeframe_minutes": int, "trigger_type": "CROSS_ABOVE"|"CROSS_BELOW", "threshold": float}\n\n'
        "Examples:\n"
        'Transcript: Buy 100 shares of AAPL at market\n'
        'JSON: {"action":"BUY","asset_class":"EQUITY","symbol":"AAPL","quantity":100,"order_type":"MARKET"}\n'
        'Transcript: Buy 100 AAPL if price crosses above 150\n'
        'JSON: {"action":"BUY","asset_class":"EQUITY","symbol":"AAPL","quantity":100,"order_type":"MARKET","price_trigger":{"trigger_type":"CROSS_ABOVE","price":150.0}}\n'
        'Transcript: Buy 10 ATM calls of AAPL current expiry\n'
        'JSON: {"action":"BUY","asset_class":"OPTIONS","symbol":"AAPL","quantity":10,"order_type":"MARKET","right":"CALL","moneyness":"ATM","expiry_term":"CURRENT"}\n'
        'Transcript: Buy AAPL bull call spread 150/155 at 2.00 limit\n'
        'JSON: {"action":"BUY","asset_class":"OPTIONS","symbol":"AAPL","quantity":1,"order_type":"LIMIT","limit_price":2.0,"legs":[{"action":"BUY","right":"CALL","strike":150.0,"quantity":1},{"action":"SELL","right":"CALL","strike":155.0,"quantity":1}]}\n'
        'Transcript: Buy 100 AAPL if RSI crosses above 70 on 5-min candle\n'
        'JSON: {"action":"BUY","asset_class":"EQUITY","symbol":"AAPL","quantity":100,"order_type":"MARKET","indicator_trigger":{"indicator":"RSI","period":14,"timeframe_minutes":5,"trigger_type":"CROSS_ABOVE","threshold":70.0}}\n'
        'Transcript: Buy AAPL if SPY drops below 5100\n'
        'JSON: {"action":"BUY","asset_class":"EQUITY","symbol":"AAPL","quantity":100,"order_type":"MARKET","cross_asset_trigger":{"trigger_symbol":"SPY","trigger_type":"CROSS_BELOW","price":5100.0}}\n'
    )

    def __init__(self, llm: LLMClient, normalizer: TranscriptNormalizer | None = None) -> None:
        self._llm = llm
        self._normalizer = normalizer or TranscriptNormalizer()

    def parse(self, transcript: str) -> ValidatedOrderPayload:
        """Parse *transcript* and return a validated order payload.

        Raises ``ValueError`` if the LLM response cannot be parsed or validated.
        """
        normalized = self._normalizer.normalize(transcript)
        schema = ValidatedOrderPayload.model_json_schema()
        prompt = self._build_initial_prompt(transcript, normalized)
        last_error = ""
        last_raw = ""
        last_was_json_error = False

        for attempt in range(3):
            raw = self._llm.generate(prompt, schema=schema)
            last_raw = raw
            try:
                data = self._load_json(raw)
                return ValidatedOrderPayload(**data)
            except json.JSONDecodeError as exc:
                last_error = str(exc)
                last_was_json_error = True
            except ValidationError as exc:
                last_error = str(exc)
                last_was_json_error = False

            if attempt < 2:
                prompt = self._build_retry_prompt(
                    original_transcript=transcript,
                    normalized=normalized,
                    previous_response=raw,
                    validation_error=last_error,
                    schema=schema,
                )

        if last_was_json_error:
            raise ValueError(
                f"LLM returned non-JSON after 3 attempts: {last_raw!r}; last error: {last_error}"
            )
        raise ValueError(
            f"LLM response failed validation after 3 attempts: {last_error}; raw response: {last_raw!r}"
        )

    def _build_initial_prompt(
        self, transcript: str, normalized: NormalizedTranscript
    ) -> str:
        hints = "\n".join(f"- {hint}" for hint in normalized.hints) or "- None"
        return (
            f"{self.SYSTEM_PROMPT}\n\n"
            f"Original transcript: {transcript}\n"
            f"Normalized transcript: {normalized.transcript}\n"
            f"Parser hints:\n{hints}\n\n"
            "Return corrected raw JSON only."
        )

    def _build_retry_prompt(
        self,
        original_transcript: str,
        normalized: NormalizedTranscript,
        previous_response: str,
        validation_error: str,
        schema: dict[str, Any],
    ) -> str:
        hints = "\n".join(f"- {hint}" for hint in normalized.hints) or "- None"
        return (
            f"{self.SYSTEM_PROMPT}\n\n"
            "The previous response was invalid. Correct it and return raw JSON only.\n\n"
            f"Original transcript: {original_transcript}\n"
            f"Normalized transcript: {normalized.transcript}\n"
            f"Parser hints:\n{hints}\n"
            f"Previous response: {previous_response}\n"
            f"Validation error: {validation_error}\n"
            f"Allowed enum values: {json.dumps(self._allowed_enum_values(), sort_keys=True)}\n"
            f"JSON schema: {json.dumps(schema, sort_keys=True)}\n"
        )

    def _load_json(self, raw: str) -> Any:
        data = json.loads(raw)
        return self._remove_none_values(data)

    def _remove_none_values(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: self._remove_none_values(v)
                for k, v in value.items()
                if v is not None
            }
        if isinstance(value, list):
            return [self._remove_none_values(item) for item in value]
        return value

    def _allowed_enum_values(self) -> dict[str, list[str]]:
        return {
            "action": [item.value for item in Action],
            "asset_class": [item.value for item in AssetClass],
            "order_type": [item.value for item in OrderType],
            "right": [item.value for item in OptionRight],
            "moneyness": [item.value for item in Moneyness],
            "expiry_term": [item.value for item in ExpiryTerm],
            "trigger_type": [item.value for item in TriggerType],
            "indicator": [item.value for item in IndicatorType],
        }
