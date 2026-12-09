"""HubSpot CRM adapter (https://developers.hubspot.com/docs/api/crm).

Auth: private-app access token (HUBSPOT_ACCESS_TOKEN) or OAuth refresh-token flow
(HUBSPOT_CLIENT_ID / HUBSPOT_CLIENT_SECRET / HUBSPOT_REFRESH_TOKEN -> POST /oauth/v1/token).
Required scopes: crm.objects.contacts.read/write, crm.objects.companies.read/write, crm.objects.deals.read/write.
"""
from __future__ import annotations

import hashlib
import threading
import time

import httpx

from app.core.config import settings
from app.integrations.base import ConnectionTestResult, HttpProvider, ProviderError, with_retries

_token_lock = threading.Lock()
_token_cache: dict = {}


class HubSpotLive(HttpProvider):
    name = "hubspot"
    provider_label = "hubspot"
    mode = "live"
    base_url = "https://api.hubapi.com"

    def _access_token(self) -> str:
        if settings.hubspot_access_token:
            return settings.hubspot_access_token
        with _token_lock:
            if _token_cache.get("exp", 0) > time.time() + 60:
                return _token_cache["token"]

            def _refresh():
                r = httpx.post(f"{self.base_url}/oauth/v1/token", data={
                    "grant_type": "refresh_token", "client_id": settings.hubspot_client_id,
                    "client_secret": settings.hubspot_client_secret, "refresh_token": settings.hubspot_refresh_token,
                }, timeout=10)
                r.raise_for_status()
                return r.json()

            data, _ = with_retries("hubspot", _refresh)
            _token_cache.update(token=data["access_token"], exp=time.time() + int(data.get("expires_in", 1800)))
            return _token_cache["token"]

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access_token()}", "Content-Type": "application/json"}

    def test_connection(self) -> ConnectionTestResult:
        self.request("GET", "/crm/v3/objects/contacts", params={"limit": 1})
        return ConnectionTestResult("hubspot", True, "live", "HubSpot token valid; contacts readable")

    def _search(self, obj: str, prop: str, value: str) -> str | None:
        body = {"filterGroups": [{"filters": [{"propertyName": prop, "operator": "EQ", "value": value}]}], "limit": 1, "properties": [prop]}
        data = self.request("POST", f"/crm/v3/objects/{obj}/search", json=body)
        results = data.get("results") or []
        return results[0]["id"] if results else None

    def upsert_contact(self, properties: dict) -> tuple[str, str]:
        existing = self._search("contacts", "email", properties["email"]) if properties.get("email") else None
        if existing:
            self.request("PATCH", f"/crm/v3/objects/contacts/{existing}", json={"properties": properties})
            return existing, "update"
        data = self.request("POST", "/crm/v3/objects/contacts", json={"properties": properties})
        return data["id"], "create"

    def upsert_company(self, properties: dict) -> tuple[str, str]:
        existing = self._search("companies", "domain", properties["domain"]) if properties.get("domain") else None
        if existing:
            self.request("PATCH", f"/crm/v3/objects/companies/{existing}", json={"properties": properties})
            return existing, "update"
        data = self.request("POST", "/crm/v3/objects/companies", json={"properties": properties})
        return data["id"], "create"

    def associate_contact_company(self, contact_id: str, company_id: str) -> None:
        self.request("PUT", f"/crm/v4/objects/contacts/{contact_id}/associations/default/companies/{company_id}")

    def create_deal(self, properties: dict, contact_id: str | None, company_id: str | None) -> str:
        assoc = []
        if contact_id:
            assoc.append({"to": {"id": contact_id}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 3}]})
        if company_id:
            assoc.append({"to": {"id": company_id}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 5}]})
        data = self.request("POST", "/crm/v3/objects/deals", json={"properties": properties, "associations": assoc})
        return data["id"]


class HubSpotSimulated:
    """Same interface; deterministic IDs; no network. Every record it produces is labelled `hubspot_simulated`."""

    name = "hubspot"
    provider_label = "hubspot_simulated"
    mode = "mock"

    @staticmethod
    def _id(kind: str, key: str) -> str:
        return f"sim-{kind}-{hashlib.sha1(key.encode()).hexdigest()[:10]}"

    def test_connection(self) -> ConnectionTestResult:
        return ConnectionTestResult("hubspot", True, "mock",
                                    "Simulated HubSpot active (no real CRM writes). Set HUBSPOT_ACCESS_TOKEN for live sync.")

    def upsert_contact(self, properties: dict) -> tuple[str, str]:
        if not properties.get("email"):
            raise ProviderError("hubspot", "bad_request", "Contact email is required for CRM sync")
        if properties["email"].endswith("@invalid.example"):
            raise ProviderError("hubspot", "bad_request", "Simulated validation error: INVALID_EMAIL")
        return self._id("contact", properties["email"].lower()), "create"

    def upsert_company(self, properties: dict) -> tuple[str, str]:
        return self._id("company", (properties.get("domain") or properties.get("name", "")).lower()), "create"

    def associate_contact_company(self, contact_id: str, company_id: str) -> None:
        return None

    def create_deal(self, properties: dict, contact_id: str | None, company_id: str | None) -> str:
        return self._id("deal", f"{properties.get('dealname')}:{contact_id}")


def get_hubspot():
    return HubSpotLive() if settings.provider_configured("hubspot") else HubSpotSimulated()
