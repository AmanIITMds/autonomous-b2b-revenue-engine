# Autonomous B2B Revenue Engine

**From Prospect Discovery to Revenue Intelligence — Autonomously.**

An AI-powered B2B GTM Engineering, Data Enrichment, Lead Qualification, CRM Automation, and Revenue Intelligence platform built with **FastAPI**, **PostgreSQL**, **Redis**, **Google Gemini**, **scikit-learn**, **React + TypeScript**, **Tailwind CSS**, and **Recharts**.

---

## Problem Statement & Business Use Case

Modern B2B SaaS revenue teams struggle with fragmented GTM tooling: prospect lists live in spreadsheets, enrichment happens in disconnected point tools, AI outreach hallucinates company facts, CRM syncs lack auditability, and attribution is guesswork.

**Example Scenario (Built-in Demo Workspace):**
An HR Management Software vendor (**HRPulse**) targeting 100 new mid-market and enterprise customers uses the platform as one connected system to:
1. Define Ideal Customer Profiles (industries, headcount, tech stack, hiring signals, decision-maker roles) and transparent scoring weights.
2. Discover and deduplicate prospects via CSV imports and Apollo search.
3. Enrich records through a multi-provider waterfall (**Database → Apollo → Clay → Public Website**) with field-level source attribution and cost tracking.
4. Detect evidence-backed buying signals using **Google Gemini** (or a deterministic rule-based extractor when no API key is set) with strict verbatim-excerpt validation.
5. Score leads with an explainable 0–100 hybrid model + optional `scikit-learn` conversion propensity model.
6. Synchronize qualified accounts/contacts/deals to **HubSpot** with full sync history and retry handling.
7. Generate personalized outbound drafts into a **mandatory human approval queue** before sending via **Smartlead** (with suppression lists, daily limits, and unsubscribe links).
8. Orchestrate workflows via **n8n** webhooks or the built-in job orchestrator.
9. Measure full-funnel conversion, last-touch revenue attribution, and **A/B experiments** with statistical significance testing, plus CSV and Power BI `.xlsx` exports.

---

## System Architecture

```mermaid
flowchart TD
    A[Data Sources: CSV, Apollo, Public Websites] --> B[Data Engineering: Normalization, Dedup, Waterfall Enrichment]
    B --> C[AI Intelligence: Gemini Account Research & Buying-Intent Signals]
    C --> D[Hybrid Scoring: Explainable 0-100 + scikit-learn Propensity]
    D --> E[Automation Center: n8n Webhooks or Internal Orchestrator]
    E --> F[Revenue Execution: HubSpot CRM Sync & Human-Approved Smartlead Outbound]
    F --> G[Revenue Intelligence: PostgreSQL Funnel, Attribution, A/B Stats, Power BI Export]
```

See [docs/architecture.md](docs/architecture.md) for service boundaries, security controls, and sequence details.

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, TanStack Query, React Router, Recharts, Lucide Icons
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, JWT (`PyJWT` + `bcrypt`), `slowapi`
- **Database & Cache:** PostgreSQL 16 (JSONB, normalized 33-table schema), Redis 7 (with in-memory fallback for zero-infra local dev)
- **AI & ML:** `google-genai` SDK (`gemini-2.5-flash` structured JSON output), `scikit-learn` (LogisticRegression baseline vs GradientBoostingClassifier), `scipy` (two-proportion z-test)
- **GTM Integrations:** HubSpot CRM, Apollo.io, Clay Webhooks, Smartlead, n8n (each with live + clearly labelled mock/simulated adapters)

---

## Quick Start (Local Development)

### Option A: Docker Compose (Recommended when Docker is installed)

```bash
cp .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:8080`
- Backend API & Swagger Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`
- Optional n8n: `docker compose --profile automation up --build` (`http://localhost:5678`)

### Option B: Run Locally Without Docker (Laptop Mode)

1. **Backend:**
   ```bash
   cd backend
   uv venv .venv --python 3.12
   uv pip install --python .venv/Scripts/python.exe -r requirements.txt
   .venv/Scripts/alembic.exe upgrade head
   .venv/Scripts/python.exe scripts/seed.py
   .venv/Scripts/uvicorn.exe app.main:app --reload --port 8000
   ```
2. **Frontend:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. Open `http://localhost:5173` and click **Launch Demo Workspace** (or sign in with `demo@revenueengine.example` / `DemoEngine2026!`).

---

## Demo Mode & Simulated Integrations

The platform works **end-to-end without any paid API keys**:
- **60 fictional `.example` companies** and **120 fictional contacts** across 10 industries and 18 geographies.
- Every demo record and simulated CRM/outbound event is explicitly marked `DEMO DATA` / `is_simulated=True`.
- Real integrations activate automatically when the corresponding environment variables (`GEMINI_API_KEY`, `HUBSPOT_ACCESS_TOKEN`, `APOLLO_API_KEY`, `CLAY_WEBHOOK_URL`, `SMARTLEAD_API_KEY`, `N8N_BASE_URL`) are set in `.env`.

---

## Testing

- **Backend (pytest):** `cd backend && .venv/Scripts/pytest.exe -v`
- **PostgreSQL + Alembic verification:** `cd backend && .venv/Scripts/python.exe scripts/verify_postgres.py`
- **Frontend (Vitest + TypeScript):** `cd frontend && npm run typecheck && npm test`
- **End-to-End (Playwright):** `cd frontend && npx playwright test`

---

## Documentation Index

- [Architecture](docs/architecture.md)
- [Database Schema](docs/database-schema.md)
- [API Reference](docs/api-reference.md)
- [Integrations Setup](docs/integrations.md)
- [Scoring Engine & ML Pipeline](docs/scoring-engine.md)
- [AI Research & Evidence Validation](docs/ai-research.md)
- [Deployment Guide](docs/deployment.md)
- [Testing Guide](docs/testing.md)
- [User Guide](docs/user-guide.md)

---

## Security & Known Limitations

- **Zero Secrets in Frontend / Git:** All API keys reside strictly in backend environment variables; `.env` and local DBs are excluded via `.gitignore`.
- **Mandatory Human-in-the-Loop Outbound:** Unapproved or post-approval-edited drafts are blocked (`422 compliance_blocked`) from sending.
- **Known Limitations:** Live Apollo people search/enrichment, HubSpot, Clay, Smartlead, and Gemini require valid external API keys/plans; without them, the platform runs on its deterministic `.example` mock adapters.
