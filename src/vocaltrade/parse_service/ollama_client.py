"""Ollama LLM Client implementation."""
from __future__ import annotations

import os
from typing import Any

import httpx

from vocaltrade.parse_service import LLMClient


DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"


class OllamaLLMClient(LLMClient):
    """Real implementation of LLMClient using local Ollama API."""

    def __init__(self, model_name: str | None = None, base_url: str | None = None):
        self.model_name = model_name or os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
        self.base_url = base_url or os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)

    def generate(self, prompt: str, schema: dict[str, Any] | None = None) -> str:
        """Call Ollama to generate a response for the given prompt."""
        payload = self._build_payload(prompt, schema=schema)
        try:
            return self._post_generate(payload)
        except httpx.HTTPStatusError as exc:
            if schema is None or not self._is_schema_compatibility_error(exc):
                raise
            fallback_payload = self._build_payload(prompt, schema=None)
            return self._post_generate(fallback_payload)

    def _build_payload(self, prompt: str, schema: dict[str, Any] | None) -> dict[str, Any]:
        return {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
            "format": schema if schema is not None else "json",
            "options": {
                "temperature": 0.0,
            },
        }

    def _post_generate(self, payload: dict[str, Any]) -> str:
        url = f"{self.base_url}/api/generate"
        with httpx.Client(timeout=120.0) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        return self._clean_response(data.get("response", ""))

    def _is_schema_compatibility_error(self, exc: httpx.HTTPStatusError) -> bool:
        status_code = exc.response.status_code
        if status_code not in {400, 404, 422, 500}:
            return False
        body = exc.response.text.lower()
        return any(term in body for term in ("format", "schema", "json schema", "invalid"))

    def _clean_response(self, text: str) -> str:
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return text.strip()
