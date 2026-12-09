"""Google Gemini adapter using the official `google-genai` SDK with structured JSON output.

AI calls are bounded by a per-process rate limiter (AI_MAX_CALLS_PER_MINUTE) and only made on explicit actions.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque

from pydantic import BaseModel

from app.core.config import settings
from app.integrations.base import ConnectionTestResult, ProviderError


class _RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.calls: deque[float] = deque()
        self.lock = threading.Lock()

    def check(self) -> None:
        with self.lock:
            now = time.time()
            while self.calls and now - self.calls[0] > 60:
                self.calls.popleft()
            if len(self.calls) >= self.per_minute:
                raise ProviderError("gemini", "rate_limited", "Local AI rate limit reached; try again shortly", retryable=True)
            self.calls.append(now)


_limiter = _RateLimiter(settings.ai_max_calls_per_minute)


class GeminiClient:
    name = "gemini"

    @property
    def configured(self) -> bool:
        return bool(settings.gemini_api_key)

    @property
    def model(self) -> str:
        return settings.gemini_model

    def _client(self):
        if not self.configured:
            raise ProviderError("gemini", "not_configured", "GEMINI_API_KEY not set")
        from google import genai

        return genai.Client(api_key=settings.gemini_api_key)

    def test_connection(self) -> ConnectionTestResult:
        if not self.configured:
            return ConnectionTestResult("gemini", False, "mock",
                                        "GEMINI_API_KEY not set — research uses the rule-based evidence extractor and template email composer")
        try:
            info = self._client().models.get(model=self.model)
            return ConnectionTestResult("gemini", True, "live", f"Gemini reachable; model {getattr(info, 'name', self.model)}")
        except Exception as exc:  # noqa: BLE001
            raise ProviderError("gemini", "auth", f"Gemini connection failed: {type(exc).__name__}") from exc

    def generate_json(self, prompt: str, schema: type[BaseModel], *, system: str | None = None, temperature: float = 0.2) -> dict:
        _limiter.check()
        from google.genai import types

        try:
            resp = self._client().models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=temperature,
                ),
            )
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            kind = "rate_limited" if "429" in msg or "RESOURCE_EXHAUSTED" in msg else "server"
            raise ProviderError("gemini", kind, f"Gemini call failed: {type(exc).__name__}", retryable=kind == "rate_limited") from exc
        text = resp.text or "{}"
        try:
            return schema.model_validate_json(text).model_dump()
        except Exception:
            try:
                return schema.model_validate(json.loads(text)).model_dump()
            except Exception as exc:  # noqa: BLE001
                raise ProviderError("gemini", "bad_response", "Gemini returned output that failed schema validation") from exc


gemini = GeminiClient()
