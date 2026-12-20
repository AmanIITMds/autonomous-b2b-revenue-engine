# Native setup and tests

Use Python 3.12 and Node 22. Start from a clean shell without provider credentials. Create and activate a virtual environment in backend. The commands below assume the environment is active.

```sh
cd backend
python -m pip install -r requirements.lock pytest
python -m pytest -q
alembic upgrade head
python -m uvicorn app.main:app --port 8000
```

In a second terminal from the project root run the following.

```sh
cd frontend
npm ci
npm test
npm run build
npm run dev
```

Open http://127.0.0.1:5173 and select Launch Demo Workspace. In another frontend shell run `npx playwright install chromium` and `npm run e2e`. For the combined image, set E2E_URL to http://127.0.0.1:8080 before running the browser tests.

## PostgreSQL smoke test

Only use a new disposable PostgreSQL database. Set DATABASE_URL and DISPOSABLE_DATABASE=yes in a clean environment with no provider credentials. From backend run `alembic upgrade head`, `alembic check` and `python -m scripts.check_release`. This creates an owner and workflow records. To test seeding, use a separate database with development settings. The optional scripts/verify_postgres.py helper requires pgserver and Unix socket support.

CI repeats the tests and adds Docker Compose validation. Regenerate the Python lock on Linux with Python 3.12 using `uv pip compile requirements.txt -o requirements.lock` after dependency changes.
