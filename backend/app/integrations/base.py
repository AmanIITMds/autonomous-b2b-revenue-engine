"""Shared integration primitives: error normalization, retries, timeouts and rate-limit handling."""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx

from app.core.logging import get_logger, log_event

logger = get_logger("integrations")


class ProviderError(Exception):
    """Normalized provider error. `kind` in: auth|rate_limited|timeout|not_found|bad_request|server|network|not_configured."""

    def __init__(self, provider: str, kind: str, message: str, *, status: int | None = None, retryable: bool = False):
        super().__init__(f"[{provider}] {kind}: {message}")
        self.provider = provider
        self.kind = kind
        self.message = message
        self.status = status
        self.retryable = retryable

    def to_dict(self) -> dict:
        return {"provider": self.provider, "kind": self.kind, "message": self.message, "status": self.status}


@dataclass
class ConnectionTestResult:
    provider: str
    ok: bool
    mode: str  # live|mock
    message: str
    details: dict = field(default_factory=dict)


def normalize_http_error(provider: str, exc: Exception) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    if isinstance(exc, httpx.TimeoutException):
        return ProviderError(provider, "timeout", "Request timed out", retryable=True)
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        text = exc.response.text[:300]
        if code in (401, 403):
            return ProviderError(provider, "auth", f"Authentication/permission error ({code})", status=code)
        if code == 404:
            return ProviderError(provider, "not_found", "Resource not found", status=code)
        if code == 429:
            return ProviderError(provider, "rate_limited", "Rate limit exceeded", status=code, retryable=True)
        if code >= 500:
            return ProviderError(provider, "server", f"Provider server error ({code})", status=code, retryable=True)
        return ProviderError(provider, "bad_request", f"Rejected request ({code}): {text}", status=code)
    if isinstance(exc, httpx.HTTPError):
        return ProviderError(provider, "network", type(exc).__name__, retryable=True)
    return ProviderError(provider, "unknown", type(exc).__name__)


def with_retries(provider: str, fn: Callable[[], Any], *, attempts: int = 3, base_delay: float = 0.5,
                 sleep: Callable[[float], None] = time.sleep) -> tuple[Any, int]:
    """Run fn with exponential backoff + jitter on retryable errors. Returns (result, attempts_used)."""
    last: ProviderError | None = None
    for i in range(1, attempts + 1):
        try:
            return fn(), i
        except Exception as exc:  # noqa: BLE001
            last = normalize_http_error(provider, exc)
            log_event(logger, "provider_call_failed", provider=provider, attempt=i, kind=last.kind)
            if not last.retryable or i == attempts:
                break
            delay = base_delay * (2 ** (i - 1)) + random.uniform(0, base_delay / 2)
            sleep(delay)
    assert last is not None
    last.attempts = attempts  # type: ignore[attr-defined]
    raise last


class HttpProvider:
    """Base for live HTTP adapters."""

    name = "base"
    base_url = ""
    timeout = 15.0

    def _headers(self) -> dict:
        return {}

    def _params(self) -> dict:
        return {}

    def request(self, method: str, path: str, *, json: Any = None, params: dict | None = None) -> Any:
        def _do():
            with httpx.Client(base_url=self.base_url, timeout=self.timeout) as client:
                resp = client.request(method, path, json=json, params={**self._params(), **(params or {})}, headers=self._headers())
                if resp.status_code == 429:
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit() and int(retry_after) <= 10:
                        time.sleep(int(retry_after))
                resp.raise_for_status()
                return resp.json() if resp.content else {}

        result, _ = with_retries(self.name, _do)
        return result
