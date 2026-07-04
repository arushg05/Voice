from __future__ import annotations

from vocaltrade.parse_service.ollama_client import OllamaLLMClient


def test_default_model_is_qwen25_7b(monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)

    client = OllamaLLMClient()

    assert client.model_name == "qwen2.5:7b"


def test_ollama_model_env_overrides_default(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "custom-model")

    client = OllamaLLMClient()

    assert client.model_name == "custom-model"


def test_default_base_url_uses_working_ollama_port(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)

    client = OllamaLLMClient()

    assert client.base_url == "http://127.0.0.1:11434"


def test_ollama_base_url_env_overrides_default(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")

    client = OllamaLLMClient()

    assert client.base_url == "http://127.0.0.1:11434"


def test_schema_is_sent_as_format_when_provided():
    client = OllamaLLMClient(model_name="qwen2.5:7b")
    schema = {"type": "object", "properties": {"symbol": {"type": "string"}}}

    payload = client._build_payload("parse this", schema=schema)

    assert payload["format"] == schema
    assert payload["model"] == "qwen2.5:7b"
    assert payload["options"]["temperature"] == 0.0


def test_json_format_is_used_without_schema():
    client = OllamaLLMClient(model_name="qwen2.5:7b")

    payload = client._build_payload("parse this", schema=None)

    assert payload["format"] == "json"



