"""Smartlead adapter (https://api.smartlead.ai/reference).

Base URL https://server.smartlead.ai/api/v1, auth via `api_key` query parameter.
Approved, personalized content is passed as lead custom fields (custom_subject / custom_body) which the
Smartlead sequence template references as {{custom_subject}} / {{custom_body}}. Campaigns are created
in DRAFTED state; starting a campaign is left to a human in Smartlead (no automatic sending).
Reply tracking: Smartlead webhooks (EMAIL_REPLY, LEAD_UNSUBSCRIBED) -> POST /api/v1/webhooks/smartlead.
"""
from __future__ import annotations

import hashlib

from app.core.config import settings
from app.integrations.base import ConnectionTestResult, HttpProvider, ProviderError


class SmartleadLive(HttpProvider):
    name = "smartlead"
    provider_label = "smartlead"
    mode = "live"
    base_url = "https://server.smartlead.ai/api/v1"

    def _params(self) -> dict:
        return {"api_key": settings.smartlead_api_key or ""}

    def test_connection(self) -> ConnectionTestResult:
        data = self.request("GET", "/campaigns")
        n = len(data) if isinstance(data, list) else 0
        return ConnectionTestResult("smartlead", True, "live", f"Smartlead API key valid ({n} campaigns visible)")

    def create_campaign(self, name: str) -> str:
        data = self.request("POST", "/campaigns/create", json={"name": name})
        if not isinstance(data, dict) or not data.get("id"):
            raise ProviderError("smartlead", "invalid_response", "Campaign ID missing")
        return str(data["id"])

    def add_lead(self, campaign_id: str, lead: dict) -> str:
        body = {
            "lead_list": [lead],
            "settings": {"ignore_global_block_list": False, "ignore_unsubscribe_list": False,
                         "ignore_duplicate_leads_in_other_campaign": False},
        }
        data = self.request("POST", f"/campaigns/{campaign_id}/leads", json=body)
        if not isinstance(data, dict) or data.get("upload_count") != 1:
            raise ProviderError("smartlead", "invalid_response", "Upload unconfirmed")
        return f"upload-{lead['custom_fields']['draft_id']}"

    def campaign_analytics(self, campaign_id: str) -> dict:
        return self.request("GET", f"/campaigns/{campaign_id}/analytics")


class SmartleadSimulated:
    name = "smartlead"
    provider_label = "smartlead_simulated"
    mode = "mock"

    def test_connection(self) -> ConnectionTestResult:
        return ConnectionTestResult("smartlead", True, "mock",
                                    "Simulated Smartlead active: no real emails are sent. Set SMARTLEAD_API_KEY for live execution.")

    def create_campaign(self, name: str) -> str:
        return f"sim-campaign-{hashlib.sha1(name.encode()).hexdigest()[:8]}"

    def add_lead(self, campaign_id: str, lead: dict) -> str:
        return f"sim-msg-{hashlib.sha1((campaign_id + lead['email']).encode()).hexdigest()[:12]}"

    def campaign_analytics(self, campaign_id: str) -> dict:
        return {"simulated": True, "campaign_id": campaign_id}


def get_smartlead():
    return SmartleadLive() if settings.smartlead_api_key else SmartleadSimulated()
