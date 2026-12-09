# Deployment Guide

## Docker Compose
1. `cp .env.example .env` and set `JWT_SECRET_KEY` (>= 32 chars) and any optional API keys.
2. Run `docker compose up --build` (add `--profile automation` to include n8n).

## Render (`render.yaml`)
Push the repository to GitHub and create a **Blueprint** on Render using `render.yaml` to provision:
1. Managed PostgreSQL (`revenue-engine-db`)
2. Managed Redis (`revenue-engine-redis`)
3. FastAPI Web Service (`revenue-engine-api`) running `alembic upgrade head && uvicorn app.main:app`
4. Static Frontend (`revenue-engine-web`) built from `frontend/`
