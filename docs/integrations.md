# Integrations Guide

| Provider | Environment Variables | Live Behavior | Fallback When Unconfigured |
|---|---|---|---|
| **Google Gemini** | `GEMINI_API_KEY`, `GEMINI_MODEL` | Structured JSON account research & personalized email generation via `google-genai` | Rule-based evidence extractor & template email composer |
| **HubSpot CRM** | `HUBSPOT_ACCESS_TOKEN` (or `HUBSPOT_CLIENT_ID` / `SECRET` / `REFRESH_TOKEN`) | Upserts contacts/companies, creates associations & deals via CRM v3/v4 | `hubspot_simulated` deterministic local sync |
| **Apollo.io** | `APOLLO_API_KEY` | People search (`mixed_people/api_search`), org/person enrichment | `apollo_mock` backed by `.example` demo universe |
| **Clay** | `CLAY_WEBHOOK_URL`, `CLAY_API_KEY`, `CLAY_CALLBACK_SECRET` | Pushes rows to Clay table webhook; receives enrichment via `/api/v1/webhooks/clay` | `clay_mock` backed by `.example` demo universe |
| **Smartlead** | `SMARTLEAD_API_KEY` | Creates drafted campaigns, uploads approved leads with custom fields | `smartlead_simulated` (zero external emails sent) |
| **n8n** | `N8N_BASE_URL`, `N8N_API_KEY`, `N8N_WEBHOOK_SECRET` | Triggers HMAC-signed webhooks; receives callbacks at `/api/v1/automation/callback` | Internal thread-pool job orchestrator |
