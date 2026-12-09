# Testing & User Guide

## Running Automated Tests
- **Backend unit & integration tests (`pytest`):**
  ```bash
  cd backend
  .venv/Scripts/pytest.exe -v
  ```
- **Real PostgreSQL migration + seed verification:**
  ```bash
  cd backend
  .venv/Scripts/python.exe scripts/verify_postgres.py
  ```
- **Frontend typecheck + Vitest:**
  ```bash
  cd frontend
  npm run typecheck && npm test
  ```
- **End-to-End Playwright:**
  Start backend (`uvicorn app.main:app --port 8000`) and frontend (`npm run dev -- --port 5173`), then run `npx playwright test` in `frontend/`.
