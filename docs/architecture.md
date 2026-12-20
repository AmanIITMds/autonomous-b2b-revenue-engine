# System Architecture

The **Autonomous B2B Revenue Engine** is built as a modular monolith with strict tenant (`organization_id`) isolation and clear boundaries between API routes, domain services, and external integration adapters.

```mermaid
flowchart LR
    UI["React + Vite SPA (12 Modules)"] --> API["FastAPI REST API (/api/v1)"]
    API --> SVC["Domain Services (Ingestion, Waterfall, Research, Scoring, CRM, Outbound, Analytics)"]
    SVC --> DB[("PostgreSQL (33 Tables)")]
    SVC --> CACHE[("Redis / Memory Fallback")]
    SVC --> INT["Provider Adapters (Live + Mock)"]
    INT --> GEM["Google Gemini (google-genai)"]
    INT --> HS["HubSpot CRM v3/v4"]
    INT --> AP["Apollo.io API"]
    INT --> CL["Clay Webhooks"]
    INT --> SL["Smartlead API"]
    INT --> N8N["n8n Workflows"]
```

## Design boundaries
1. **Organization-Level Isolation:** Requests check membership. Some records inherit scope through parent relationships. Deploy a separate database and provider configuration for each organization.
2. **Evidence-First AI:** Buying-intent signals extracted by Gemini or the rule-based engine are validated against stored `source_documents` before persistence.
3. **Human Approval Gate:** Outbound messages require an `EmailApproval` matching the current `EmailDraft.version` before dispatch.
4. **Adapter Parity:** Live and mock providers implement identical methods so demo mode exercises the real business logic.
