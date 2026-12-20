import json
import uuid

import numpy as np
import pytest
from sklearn.ensemble import GradientBoostingClassifier

from app.core.config import Settings, settings
from app.core.database import SessionLocal
from app.core.security import sign_payload
from app.models import EmailDraft, OutboundEvent
from app.services.scoring import export_artifact, predict_artifact
from sqlalchemy import select


def register(client, name="first"):
    user = client.post("/api/v1/auth/register", json={"email": f"{name}@mycompany.example",
        "full_name": "Workspace Owner", "password": "long-test-password", "organization_name": name}).json()
    return user["organization"]["id"], {"Authorization": "Bearer " + user["access_token"]}


def prospect(client, h):
    return client.post("/api/v1/prospects", headers=h, json={"full_name": "Jane Doe",
        "email": "jane+ops@sample.com", "company": "Sample", "website": "sample.com"}).json()["prospect"]


def draft(client, h, p):
    d = client.post("/api/v1/outbound/generate", headers=h, json={"prospect_id": p["id"]}).json()["id"]
    assert client.post(f"/api/v1/outbound/{d}/approve", headers=h).status_code == 200
    return d


@pytest.mark.parametrize("path", ["automation/callback", "webhooks/clay", "webhooks/smartlead"])
def test_unsigned_callback_disabled(client, path):
    assert client.post("/api/v1/" + path, json={}).status_code == 401


def test_production_config():
    with pytest.raises(RuntimeError):
        Settings(environment="production", database_url="postgres://localhost/db",
                 jwt_secret_key="replace-with-a-strong-random-32-plus-char-secret").validate_production()
    with pytest.raises(RuntimeError):
        Settings(environment="production", jwt_secret_key="a"*48, database_url="sqlite://").validate_production()


def test_demo_and_registration_closed(client, monkeypatch):
    demo = client.post("/api/v1/auth/demo-login").json()
    monkeypatch.setattr(settings, "environment", "production")
    assert client.post("/api/v1/auth/demo-login").status_code == 403
    assert client.get("/api/v1/auth/me", headers={"Authorization":"Bearer "+demo["access_token"]}).status_code == 401
    assert client.post("/api/v1/auth/register", json={"email":"owner@company.test.example",
        "full_name":"Test Owner","organization_name":"Team","password":"test-password"}).status_code == 403
    assert client.get("/health").json() == {"status":"healthy"}


def test_cross_workspace_references(client):
    _, a = register(client)
    _, b = register(client, "second")
    p = prospect(client, a)
    campaign = client.post("/api/v1/outbound/campaigns", headers=b, json={"name":"Foreign"}).json()
    assert client.post("/api/v1/outbound/generate", headers=a, json={
        "prospect_id":p["id"], "campaign_id":campaign["id"]}).status_code == 404
    icp = client.get("/api/v1/icp", headers=b).json()["items"][0]
    assert client.post("/api/v1/scoring/calculate", headers=a, json={
        "prospect_id":p["id"], "icp_id":icp["id"]}).status_code == 404
    assert client.post("/api/v1/analytics/experiments", headers=b, json={
        "name":"Test","hypothesis":"Testing", "assign_prospect_ids":[p["id"]]}).status_code == 400


def test_recipient_change_requires_review(client):
    _, h = register(client)
    p = prospect(client, h)
    d = draft(client, h, p)
    assert client.put("/api/v1/prospects/"+p["id"],headers=h,json={"email":"new@sample.com"}).status_code == 200
    assert client.post(f"/api/v1/outbound/{d}/send",headers=h).status_code == 422


def test_delivery_and_replay(client, monkeypatch):
    org, h = register(client)
    p = prospect(client, h)
    d = draft(client, h, p)
    class Fake:
        mode = "live"
        def create_campaign(self, name):
            return "123"
        def add_lead(self, cid, payload):
            assert "jane%2Bops" in payload["custom_fields"]["custom_body"]
            return "upload-123"
    monkeypatch.setattr("app.services.outbound.get_smartlead", lambda: Fake())
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "smartlead_webhook_secret", "s"*40)
    path = f"/api/v1/outbound/{d}/send"
    assert client.post(path, headers=h).status_code == 422
    monkeypatch.setattr(settings, "enable_live_outbound", True)
    assert client.post(path, headers=h).json()["status"] == "queued"
    assert client.post(path, headers=h).status_code == 422
    payload = json.dumps(dict(organization_id=org, draft_id=d, to_email=p["contact"]["email"],
                              event_id="evt1", event_type="email_sent")).encode()
    signed = {"X-Signature": sign_payload(payload, settings.smartlead_webhook_secret)}
    url = "/api/v1/webhooks/smartlead"
    assert client.post(url, content=payload+b" ", headers=signed).status_code == 401
    assert client.post(url, content=payload, headers=signed).status_code == 200
    assert client.post(url, content=payload, headers=signed).json()["duplicate"]
    with SessionLocal() as db:
        assert db.get(EmailDraft, uuid.UUID(d)).status == "sent"
        assert len(db.scalars(select(OutboundEvent).where(OutboundEvent.event_type == "sent")).all()) == 1


def test_model_parity():
    X = np.random.default_rng(5).normal(size=(120,8))
    model = GradientBoostingClassifier(random_state=5).fit(X, X[:,0]+X[:,3] > 0)
    blob = export_artifact(model)
    np.testing.assert_allclose([predict_artifact(blob,x) for x in X], model.predict_proba(X)[:,1], atol=1e-10)


def test_evidence_and_workflow(client):
    _, h = register(client)
    p = prospect(client, h)
    url = "/api/v1/research/"+p["company"]["id"]
    data = {"url":"https://sample.com/jobs","content":"We are hiring 30 engineers and expanding our HR team this quarter."}
    assert client.post(url+"/sources",headers=h,json=data).status_code == 201
    assert client.post(url+"/sources",headers=h,json=data).status_code == 409
    assert client.post(url,headers=h).status_code == 201
    path = "/api/v1/automation/trigger"
    body = {"workflow_key":"analytics_refresh","idempotency_key":"refresh-1"}
    r = client.post(path, headers=h, json=body).json()
    assert r["output"]["total_prospects"] == 1
    assert client.post(path, headers=h, json=body).json()["id"] == r["id"]
    body["workflow_key"] = "lead_scoring"
    assert client.post(path, headers=h, json=body).status_code == 409


def test_dual_suppression_and_size_limit(client, monkeypatch):
    _, h = register(client)
    p = prospect(client, h)
    d = draft(client, h, p)
    for value, kind in (("sample.com", "domain"), ("jane+ops@sample.com", "email")):
        res = client.post("/api/v1/outbound/suppression", headers=h,
                          json={"value":value,"kind":kind,"reason":"manual"})
        assert res.status_code == 201
    assert client.post(f"/api/v1/outbound/{d}/send", headers=h).status_code == 422
    monkeypatch.setattr(settings, "max_upload_bytes", 64)
    assert client.post("/api/v1/prospects/import", headers=h,
                      files={"file":("test.csv",b"x"*65,"text/csv")}).status_code == 413


def test_signed_async_completion(client, monkeypatch):
    from app.integrations.n8n.client import n8n_client
    _, h = register(client)
    p = prospect(client,h)
    monkeypatch.setattr(settings,"n8n_base_url","https://workflow.invalid")
    monkeypatch.setattr(settings,"n8n_webhook_secret","f"*40)
    monkeypatch.setattr(n8n_client, "trigger", lambda *_: {"async":True})
    job = client.post("/api/v1/automation/trigger", headers=h, json={
        "workflow_key":"prospect_enrichment","payload":{"prospect_id":p["id"]}}).json()
    assert job["status"] == "awaiting_event"
    payload = json.dumps({"execution_id":job["id"],"status":"succeeded"}).encode()
    signature = {"X-Revenue-Engine-Signature":sign_payload(payload, settings.n8n_webhook_secret)}
    for code in (200,409):
        assert client.post("/api/v1/automation/callback",content=payload,headers=signature).status_code == code
