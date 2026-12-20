"""n8n adapter.

Trigger: POST {N8N_BASE_URL}/webhook/{path} with JSON body and header
  X-Revenue-Engine-Signature: sha256=<HMAC_SHA256(body, N8N_WEBHOOK_SECRET)>
Callback: n8n POSTs results to {PUBLIC_BASE_URL}/api/v1/automation/callback signed the same way.
Connection test: GET {N8N_BASE_URL}/api/v1/workflows?limit=1 with X-N8N-API-KEY (public API), else /healthz.
"""
from __future__ import annotations

import json

import httpx

from app.core.config import settings
from app.core.security import sign_payload
from app.integrations.base import ConnectionTestResult, ProviderError, with_retries

SIGNATURE_HEADER = "X-Revenue-Engine-Signature"


class N8nClient:
    name = "n8n"

    @property
    def configured(self) -> bool:
        return bool(settings.n8n_base_url)

    def test_connection(self) -> ConnectionTestResult:
        if not self.configured:
            return ConnectionTestResult("n8n", False, "mock", "N8N_BASE_URL not set — workflows run on the internal orchestrator")
        base = settings.n8n_base_url.rstrip("/")

        def _do():
            if settings.n8n_api_key:
                r = httpx.get(f"{base}/api/v1/workflows", params={"limit": 1}, headers={"X-N8N-API-KEY": settings.n8n_api_key}, timeout=8)
            else:
                r = httpx.get(f"{base}/healthz", timeout=8)
            r.raise_for_status()
            return r.status_code

        status, _ = with_retries("n8n", _do, attempts=2)
        return ConnectionTestResult("n8n", True, "live", f"n8n reachable (HTTP {status})")

    def trigger(self, webhook_path: str, payload: dict) -> dict:
        if not self.configured:
            raise ProviderError("n8n", "not_configured", "N8N_BASE_URL not set")
        body = json.dumps(payload, default=str).encode()
        headers = {"Content-Type": "application/json"}
        if settings.n8n_trigger_token:
            headers["X-Workflow-Token"] = settings.n8n_trigger_token
        if settings.n8n_webhook_secret:
            headers[SIGNATURE_HEADER] = "sha256=" + sign_payload(body, settings.n8n_webhook_secret)
        url = f"{settings.n8n_base_url.rstrip('/')}/webhook/{webhook_path.lstrip('/')}"

        def _do():
            r = httpx.post(url, content=body, headers=headers, timeout=15)
            r.raise_for_status()
            try:
                return r.json()
            except ValueError:
                return {"status_code": r.status_code}

        return with_retries("n8n", _do, attempts=1)[0]


n8n_client = N8nClient()
