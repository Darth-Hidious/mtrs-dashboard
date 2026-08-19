from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from typing import Any

import httpx


class LlmNotConfigured(RuntimeError):
    pass


class EphemeralCredentialVault:
    """Process-memory-only OpenRouter configuration. Secrets are never returned."""

    def __init__(self):
        self._lock = threading.RLock()
        self._api_key = ""
        self._model = ""
        self._base_url = "https://openrouter.ai/api/v1"

    def configure(self, api_key: str, model: str, base_url: str) -> None:
        key = api_key.strip()
        if not key:
            raise ValueError("OpenRouter API key is empty")
        if not model.strip():
            raise ValueError("Model id is empty")
        with self._lock:
            self._api_key = key
            self._model = model.strip()
            self._base_url = base_url.rstrip("/")

    def clear(self) -> None:
        with self._lock:
            self._api_key = ""

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "configured": bool(self._api_key),
                "model": self._model,
                "base_url": self._base_url,
            }

    def secret(self) -> tuple[str, str, str]:
        with self._lock:
            if not self._api_key:
                raise LlmNotConfigured("OpenRouter is not configured")
            return self._api_key, self._model, self._base_url


@dataclass
class OpenRouterClient:
    vault: EphemeralCredentialVault
    app_url: str = "http://127.0.0.1:8080"
    app_title: str = "Mittelhessen Trend Radar"

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2500,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        api_key, configured_model, base_url = self.vault.secret()
        payload = {
            "model": model or configured_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.app_url,
            "X-Title": self.app_title,
        }
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(f"{base_url}/chat/completions", json=payload, headers=headers)
            response.raise_for_status()
            envelope = response.json()
        content = envelope["choices"][0]["message"].get("content", "")
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        parsed = self._parse_json(str(content))
        metadata = {
            "model": envelope.get("model", payload["model"]),
            "provider": "openrouter",
            "usage": envelope.get("usage", {}),
            "request_id": response.headers.get("x-request-id", ""),
        }
        return parsed, metadata

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any]:
        value = text.strip()
        if value.startswith("```"):
            value = re.sub(r"^```(?:json)?\s*|\s*```$", "", value, flags=re.I | re.S)
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            start, end = value.find("{"), value.rfind("}")
            if start < 0 or end <= start:
                raise ValueError("Model did not return a JSON object")
            parsed = json.loads(value[start : end + 1])
        if not isinstance(parsed, dict):
            raise ValueError("Model response must be a JSON object")
        return parsed
