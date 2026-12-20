from __future__ import annotations

import os
import sys
from pathlib import Path

# Tests must never load developer provider keys, Redis or remote database settings.
os.environ["DATABASE_URL"] = "sqlite://"
for key in ("REDIS_URL", "GEMINI_API_KEY", "HUBSPOT_ACCESS_TOKEN", "HUBSPOT_CLIENT_ID",
            "APOLLO_API_KEY", "CLAY_WEBHOOK_URL", "SMARTLEAD_API_KEY", "N8N_BASE_URL",
            "N8N_WEBHOOK_SECRET", "CLAY_CALLBACK_SECRET", "SMARTLEAD_WEBHOOK_SECRET"):
    os.environ[key] = ""
os.environ["ENVIRONMENT"] = "test"
os.environ["JOBS_EAGER"] = "true"
os.environ["WEBSITE_FETCH_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app.core.database import Base, SessionLocal, rebind
import app.models  # noqa: F401
from app.main import app


@pytest.fixture(scope="function")
def client(tmp_path):
    db_path = tmp_path / "test.db"
    rebind(f"sqlite:///{db_path}")
    from app.core import database as db_mod
    Base.metadata.create_all(bind=db_mod.engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=db_mod.engine)
