# Autonomous B2B Revenue Engine

A sales team has 120 prospects. Which accounts deserve attention, what evidence supports the outreach, and who approved each message?

This application brings those decisions into one workspace. It imports prospects, finds supporting passages in company documents, ranks leads, drafts messages for human review and tracks pipeline outcomes.

![Revenue overview with the fictional HRPulse dataset](docs/screens/overview.png)

**Demo data** · 60 fictional companies, 120 contacts and simulated activity. Pipeline and revenue figures illustrate reporting. They do not represent customer results.

## Run the demo

With Docker Compose installed, run this from the project root.

```sh
docker compose up --build
```

Open [the workspace](http://127.0.0.1:8080) and choose **Launch Demo Workspace**. This local setup binds to loopback and passes no provider credentials. For a native installation see [Testing and setup](docs/testing.md).

## A two-minute walkthrough

1. Open [Prospect Intelligence](docs/screens/intelligence.png). Inspect a funding signal and compare its excerpt with the source. A text match establishes provenance. A reviewer decides whether it supports the conclusion.
2. Inspect [Lead Scoring](docs/screens/scoring.png). Five configurable factors explain the 0–100 score. The separate conversion model compares gradient boosting with logistic regression.
3. In [Outbound Campaigns](docs/screens/outbound.png), approve a draft, edit it and see it return to review. Demo sends are simulated.
4. Trace a failed attempt in [Automation Center](docs/screens/automation.png). Review [Revenue Intelligence](docs/screens/revenue.png) and export the workbook.

## Engineering choices

React and TypeScript use a same-origin FastAPI service. SQLAlchemy and Alembic manage PostgreSQL. The local development server also supports SQLite. Provider adapters isolate Gemini, Apollo, Clay, HubSpot, Smartlead and n8n from the core workflow.

The application automates individual steps. An operator selects accounts, reviews evidence and authorizes outreach. Live sending starts disabled. Production targets one organization per deployment because provider credentials are process-wide.

[Release assessment](IMPLEMENTATION_STATUS.md) · [Deployment](docs/deployment.md) · [Integrations](docs/integrations.md) · [Architecture](docs/architecture.md) · [API](docs/api-reference.md) · [ML evaluation](docs/scoring-engine.md)
