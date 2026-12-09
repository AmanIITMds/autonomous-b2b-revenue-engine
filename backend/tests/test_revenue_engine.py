from __future__ import annotations

import io
import uuid

from app.core.database import SessionLocal
from app.models import Company, SourceDocument
from app.services.research import ResearchOutput, ExtractedSignal, _validate_against_docs


def _register(client, email: str, org_name: str):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": "StrongPassword123!", "full_name": "Test User", "organization_name": org_name,
    })
    assert r.status_code == 201, r.text
    return r.json()


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert body["services"]["database"]["status"] == "ok"


def test_auth_and_org_isolation(client):
    u1 = _register(client, "alice@one.example", "Org One")
    u2 = _register(client, "bob@two.example", "Org Two")
    h1, h2 = _headers(u1["access_token"]), _headers(u2["access_token"])

    # Org 1 creates a prospect
    cr = client.post("/api/v1/prospects", headers=h1, json={
        "full_name": "Jane Doe", "email": "jane@northwind-cloud.example",
        "job_title": "VP of People", "company": "Northwind Cloud", "website": "northwind-cloud.example",
    })
    assert cr.status_code == 201
    pid = cr.json()["prospect"]["id"]

    # Org 2 must NOT see Org 1's prospect
    assert client.get(f"/api/v1/prospects/{pid}", headers=h2).status_code == 404
    assert client.get("/api/v1/prospects", headers=h2).json()["total"] == 0


def test_icp_crud_and_activation(client):
    u = _register(client, "icp@test.example", "ICP Org")
    h = _headers(u["access_token"])
    initial = client.get("/api/v1/icp", headers=h).json()["items"]
    assert len(initial) == 1  # default HRTech ICP created on register

    r = client.post("/api/v1/icp", headers=h, json={
        "name": "Enterprise SaaS",
        "is_active": True,
        "target_industries": ["Software & SaaS"],
        "employee_min": 500,
        "employee_max": 5000,
        "decision_maker_roles": ["CHRO", "VP of People"],
        "scoring_weights": {"icp_fit": 40, "buying_intent": 30, "company_growth": 10, "technology": 10, "engagement": 10},
    })
    assert r.status_code == 201
    icp_id = r.json()["id"]
    assert r.json()["is_active"] is True

    dup = client.post(f"/api/v1/icp/{icp_id}/duplicate", headers=h)
    assert dup.status_code == 201
    assert "(Copy)" in dup.json()["name"]


def test_csv_import_validation_and_deduplication(client):
    u = _register(client, "csv@test.example", "CSV Org")
    h = _headers(u["access_token"])

    # Reject non-csv
    bad = client.post("/api/v1/prospects/import", headers=h, files={"file": ("bad.txt", b"hello", "text/plain")})
    assert bad.status_code == 415

    csv_content = (
        "email,first_name,last_name,job_title,company,website,industry,employee_count\n"
        "maya@northwind-cloud.example,Maya,Bennett,Chief People Officer,Northwind Cloud,northwind-cloud.example,Software & SaaS,450\n"
        "maya@northwind-cloud.example,Maya,Bennett,Chief People Officer,Northwind Cloud,northwind-cloud.example,Software & SaaS,450\n"
        "not-an-email,Bad,Row,VP,Broken Co,broken.example,Software & SaaS,100\n"
    )
    res = client.post("/api/v1/prospects/import", headers=h, files={"file": ("leads.csv", csv_content.encode(), "text/csv")})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["total_rows"] == 3
    assert body["created_count"] == 1
    assert body["duplicate_count"] == 1
    assert body["invalid_count"] == 1


def test_enrichment_research_scoring_crm_and_outbound_approval(client):
    # Use demo login which seeds realistic .example companies + contacts
    demo = client.post("/api/v1/auth/demo-login")
    assert demo.status_code == 200, demo.text
    h = _headers(demo.json()["access_token"])

    # Pick a pending prospect (from the last 10 un-enriched seeded companies)
    plist = client.get("/api/v1/prospects?enrichment_status=pending&page_size=5", headers=h).json()["items"]
    assert len(plist) >= 1
    p = plist[0]
    pid = p["id"]
    cid = p["company"]["id"]

    # 1. Enrichment waterfall
    enr = client.post("/api/v1/enrichment/run", headers=h, json={"prospect_id": pid})
    assert enr.status_code == 201, enr.text
    assert enr.json()["status"] in ("enriched", "partial")
    assert len(enr.json()["steps"]) >= 2

    # 2. AI account research + evidence-backed buying signals
    res = client.post(f"/api/v1/research/{cid}", headers=h)
    assert res.status_code == 201, res.text
    for sig in res.json()["signals"]:
        assert sig["evidence_url"]
        assert sig["evidence_excerpt"]

    # 3. Hybrid lead scoring
    sc = client.post("/api/v1/scoring/calculate", headers=h, json={"prospect_id": pid})
    assert sc.status_code == 200
    item = sc.json()["items"][0]
    assert 0 <= item["total"] <= 100
    assert "icp_fit" in item["breakdown"]

    # 4. CRM sync in demo mode
    crm = client.post("/api/v1/crm/sync", headers=h, json={"prospect_ids": [pid], "create_deal": True})
    assert crm.status_code == 200
    assert any(r["provider"] == "hubspot_simulated" and r["status"] == "success" for r in crm.json()["records"])

    # 5. Outbound draft generation + mandatory human approval enforcement
    draft = client.post("/api/v1/outbound/generate", headers=h, json={"prospect_id": pid, "step_type": "initial"})
    assert draft.status_code == 201
    did = draft.json()["id"]
    assert draft.json()["status"] == "pending_approval"

    # Attempting to send before approval must be blocked (422)
    blocked = client.post(f"/api/v1/outbound/{did}/send", headers=h)
    assert blocked.status_code == 422

    # Approve, then edit -> must reset to pending_approval
    app_r = client.post(f"/api/v1/outbound/{did}/approve", headers=h, json={"notes": "LGTM"})
    assert app_r.status_code == 200
    assert app_r.json()["status"] == "approved"

    edited = client.put(f"/api/v1/outbound/{did}", headers=h, json={"subject": "Updated subject line"})
    assert edited.status_code == 200
    assert edited.json()["status"] == "pending_approval"

    # Re-approve and send
    client.post(f"/api/v1/outbound/{did}/approve", headers=h, json={"notes": "Re-approved"})
    sent = client.post(f"/api/v1/outbound/{did}/send", headers=h)
    assert sent.status_code == 200
    assert sent.json()["status"] == "sent"


def test_evidence_validator_rejects_hallucinations(client):
    doc = SourceDocument(
        id=uuid.uuid4(), organization_id=uuid.uuid4(), company_id=uuid.uuid4(),
        url="https://acme.example/careers", title="Careers", doc_type="careers",
        content="We are hiring 12 Account Executives in Austin.", content_hash="abc",
    )
    output = ResearchOutput(
        summary="Test",
        signals=[
            ExtractedSignal(
                category="SALES_HIRING", description="Hiring AEs",
                evidence_url="https://acme.example/careers",
                evidence_excerpt="hiring 12 Account Executives",
                signal_strength=0.8, confidence=0.9, recommended_action="Reach out",
            ),
            ExtractedSignal(
                category="FUNDING", description="Raised $50M",
                evidence_url="https://acme.example/careers",
                evidence_excerpt="raised $50M from Imaginary VC",  # NOT in doc!
                signal_strength=0.9, confidence=0.9, recommended_action="Congratulate",
            ),
        ],
    )
    valid, rejected = _validate_against_docs(output, [doc])
    assert len(valid) == 1
    assert valid[0][0].category == "SALES_HIRING"
    assert len(rejected) == 1
    assert rejected[0]["category"] == "FUNDING"


def test_automation_failure_and_retry_and_analytics(client):
    demo = client.post("/api/v1/auth/demo-login").json()
    h = _headers(demo["access_token"])

    # Trigger simulated failure
    fail = client.post("/api/v1/automation/trigger", headers=h, json={
        "workflow_key": "lead_scoring", "payload": {"simulate_failure": True},
    })
    assert fail.status_code == 201
    assert fail.json()["status"] == "failed"

    # Retry succeeds
    ret = client.post(f"/api/v1/automation/{fail.json()['id']}/retry", headers=h)
    assert ret.status_code == 201
    assert ret.json()["status"] == "succeeded"
    assert ret.json()["attempt"] == 2

    # Analytics & exports
    ov = client.get("/api/v1/analytics/overview", headers=h)
    assert ov.status_code == 200
    assert ov.json()["total_prospects"] >= 100

    fn = client.get("/api/v1/analytics/funnel", headers=h)
    assert fn.status_code == 200
    assert len(fn.json()["stages"]) >= 10

    exps = client.get("/api/v1/analytics/experiments", headers=h)
    assert exps.status_code == 200
    assert len(exps.json()["items"]) >= 1

    csv_exp = client.get("/api/v1/analytics/export/csv", headers=h)
    assert csv_exp.status_code == 200
    assert "prospect_id" in csv_exp.text

    pbi = client.get("/api/v1/analytics/export/powerbi", headers=h)
    assert pbi.status_code == 200
    assert len(pbi.content) > 1000
