"""Smoke test with an empty, disposable PostgreSQL database, never an existing deployment."""
import os
import secrets

if os.environ.get("DISPOSABLE_DATABASE") != "yes" or not os.environ.get("DATABASE_URL","").startswith("postgres"):
    raise SystemExit("Provide a disposable PostgreSQL DATABASE_URL and DISPOSABLE_DATABASE=yes")
os.environ.update(ENVIRONMENT="production", JWT_SECRET_KEY=secrets.token_urlsafe(48))
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.api.v1.auth import provision_owner
from app.core.database import SessionLocal
from app.main import app
from app.models import Organization
from app.schemas import RegisterRequest

password = secrets.token_urlsafe(24)
with TestClient(app) as client:
    assert client.get("/health").json() == {"status":"healthy"}
    assert client.get("/api/v1/access").json() == {"sandbox":False}
    assert client.post("/api/v1/auth/demo-login").status_code == 403
    assert client.get("/docs").status_code == 404
    with SessionLocal() as db:
        if db.scalar(select(Organization.id).limit(1)):
            raise SystemExit("Database must be empty")
        owner = RegisterRequest(email="owner@release.example", full_name="Test Owner",
                                organization_name="Test Workspace", password=password)
        provision_owner(db, owner)
    login = client.post("/api/v1/auth/login", json={"email":owner.email, "password":password})
    h = {"Authorization":"Bearer "+login.json()["access_token"]}
    assert client.get("/api/v1/analytics/overview",headers=h).json()["total_prospects"] == 0
    assert client.get("/api/v1/analytics/overview").status_code == 401
    print("Production-mode checks passed")
    from concurrent.futures import ThreadPoolExecutor
    def trigger(_):
        response = client.post("/api/v1/automation/trigger", headers=h,
            json={"workflow_key":"analytics_refresh", "idempotency_key":"concurrent"})
        assert response.status_code == 201, response.text
        return response.json()["id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(trigger,range(4)))) == 1
    print("Concurrent idempotency check passed")
