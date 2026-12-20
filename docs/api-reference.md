# API Reference

Development-only interactive OpenAPI/Swagger documentation is served at `/docs` and ReDoc at `/redoc`.

### Core Endpoints (`/api/v1`)
- **Auth & Settings** `GET /access`, `POST /auth/register`, `POST /auth/login`, `POST /auth/demo-login`, `GET /auth/me`, `PUT /settings`
- **ICP:** `GET /icp`, `POST /icp`, `PUT /icp/{id}`, `POST /icp/{id}/activate`, `POST /icp/{id}/duplicate`, `DELETE /icp/{id}`
- **Prospects:** `GET /prospects`, `POST /prospects`, `POST /prospects/import`, `GET /prospects/import-batches`, `POST /prospects/apollo-search`, `POST /prospects/bulk-enrich`, `GET /prospects/{id}`, `PUT /prospects/{id}`
- **Enrichment:** `POST /enrichment/run`, `GET /enrichment/history`, `GET /enrichment/{id}`
- **Research & Signals** `POST /research/{company_id}/sources`, `GET /companies`, `POST /research/{company_id}`, `GET /research/{company_id}`, `GET /signals`, `POST /signals/{id}/review`
- **Scoring & ML:** `POST /scoring/calculate`, `GET /scoring/results`, `GET /scoring/{prospect_id}`, `POST /scoring/train`, `GET /scoring/models`
- **CRM:** `GET /crm/status`, `POST /crm/sync`, `GET /crm/history`, `GET /crm/deals`
- **Outbound:** `GET /outbound/campaigns`, `POST /outbound/campaigns`, `POST /outbound/generate`, `GET /outbound/drafts`, `PUT /outbound/{id}`, `POST /outbound/{id}/approve`, `POST /outbound/{id}/reject`, `POST /outbound/{id}/send`, `GET/POST /outbound/suppression`, `GET /outbound/unsubscribe`
- **Analytics & Exports:** `GET /analytics/overview`, `GET /analytics/funnel`, `GET /analytics/campaigns`, `GET /analytics/revenue`, `GET /analytics/experiments`, `POST /analytics/experiments`, `GET /analytics/export/csv`, `GET /analytics/export/powerbi`
- **Automation & Webhooks:** `GET /automation/workflows`, `POST /automation/trigger`, `GET /automation/executions`, `POST /automation/{id}/retry`, `POST /automation/callback`, `POST /webhooks/clay`, `POST /webhooks/smartlead`
- **Integrations:** `GET /integrations`, `POST /integrations/{provider}/test`
