"""Clay adapter.

Clay does not offer a general synchronous enrichment REST API. The officially supported pattern is:
  1. POST rows to a Clay table "Webhook" source URL (optionally authenticated with `x-clay-webhook-auth`).
  2. Clay runs its enrichment waterfall inside the table.
  3. An "HTTP API" action column in Clay POSTs results back to this platform:
     POST {PUBLIC_BASE_URL}/api/v1/webhooks/clay  (header X-Signature: sha256 HMAC with CLAY_CALLBACK_SECRET)
So the live step is asynchronous: it returns `submitted` and fields arrive via callback.
"""
from __future__ import annotations

import httpx

from app.core.config import settings
from app.demo import dataset
from app.integrations.base import ConnectionTestResult, with_retries


class ClayLive:
    name = "clay"
    mode = "live"
    is_async = True
    cost_per_call = 0.0  # Clay credits are consumed inside Clay; not exposed per call via webhook

    def _post(self, payload: dict) -> dict:
        headers = {"Content-Type": "application/json"}
        if settings.clay_api_key:
            headers["x-clay-webhook-auth"] = settings.clay_api_key

        def _do():
            r = httpx.post(settings.clay_webhook_url or "", json=payload, headers=headers, timeout=10)
            r.raise_for_status()
            return {"status": "submitted", "http_status": r.status_code}

        return with_retries("clay", _do, attempts=1)[0]

    def test_connection(self) -> ConnectionTestResult:
        res = self._post({"type": "connection_test", "source": "revenue-engine"})
        return ConnectionTestResult("clay", True, "live", "Clay webhook accepted a test row", res)

    def enrich_company(self, domain: str, *, company_id: str | None = None, prospect_id: str | None = None) -> dict:
        self._post({"domain": domain, "company_id": company_id, "prospect_id": prospect_id,
                    "callback_url": f"{settings.public_base_url}/api/v1/webhooks/clay"})
        return {"__submitted__": True}


class ClayMock:
    name = "clay"
    mode = "mock"
    is_async = False
    cost_per_call = 0.05

    def test_connection(self) -> ConnectionTestResult:
        return ConnectionTestResult("clay", True, "mock", "Mock Clay provider active (DEMO DATA). Set CLAY_WEBHOOK_URL for live table enrichment.")

    def enrich_company(self, domain: str, **_) -> dict:
        c = dataset.find_by_domain(domain)
        if not c or not c.clay_coverage:
            return {}
        return {"estimated_revenue": c.estimated_revenue, "technologies": list(c.technologies), "funding_stage": c.funding_stage,
                "employee_count": c.employee_count, "industry": c.industry, "growth_stage": c.growth_stage}


def get_clay():
    return ClayLive() if settings.clay_webhook_url else ClayMock()
