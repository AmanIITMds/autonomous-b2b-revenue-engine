"""Intelligent Enrichment Waterfall Engine.

Waterfall order:
  1. Existing database records (Company + Contact)
  2. Apollo (live if APOLLO_API_KEY, else Mock backed by demo universe)
  3. Clay (live webhook async if CLAY_WEBHOOK_URL, else Mock backed by demo universe)
  4. Permitted public website (homepage/careers/about)

Never fabricates missing fields. Records per-field source attribution, confidence, cost, and step history.
"""
from __future__ import annotations

import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import NotFound
from app.integrations.apollo.client import get_apollo
from app.integrations.base import ProviderError
from app.integrations.clay.client import get_clay
from app.integrations.website.client import get_website_reader
from app.models import Company, Contact, EnrichmentRecord, Prospect, SourceDocument
from app.models.mixins import utcnow
from app.services import normalize as N
from app.services.activity import log_activity

TARGET_COMPANY_FIELDS = [
    "name", "website", "industry", "employee_count", "estimated_revenue",
    "headquarters", "country", "technologies", "description", "funding_stage", "open_roles",
]
TARGET_CONTACT_FIELDS = ["full_name", "job_title", "email", "linkedin_url"]

PROVIDER_CONFIDENCE = {
    "database": 0.90,
    "apollo": 0.85,
    "clay": 0.88,
    "website": 0.78,
    "import": 0.65,
}


def _apply_fields(target, fields: dict, provider: str, confidence: float, field_results: dict, prefix: str = "") -> list[str]:
    applied: list[str] = []
    sources = dict(getattr(target, "field_sources", None) or {})
    for k, v in fields.items():
        if v in (None, "", []):
            continue
        cur = getattr(target, k, None)
        if cur not in (None, "", []):
            # already populated; still record in field_results if not recorded
            fk = f"{prefix}{k}"
            if fk not in field_results:
                field_results[fk] = {"value": cur, "provider": sources.get(k, {}).get("provider", "database"), "confidence": sources.get(k, {}).get("confidence", 0.9)}
            continue
        setattr(target, k, v)
        sources[k] = {"provider": provider, "confidence": confidence, "at": utcnow().isoformat()}
        field_results[f"{prefix}{k}"] = {"value": v, "provider": provider, "confidence": confidence}
        applied.append(f"{prefix}{k}")
    target.field_sources = sources
    return applied


def run_enrichment(
    db: Session,
    org_id: uuid.UUID,
    *,
    prospect_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    execution_id: uuid.UUID | None = None,
    force_refresh: bool = False,
) -> EnrichmentRecord:
    prospect: Prospect | None = None
    company: Company | None = None
    contact: Contact | None = None

    if prospect_id:
        prospect = db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == org_id)).scalar_one_or_none()
        if not prospect:
            raise NotFound("Prospect not found")
        contact = prospect.contact
        company = prospect.company
    elif company_id:
        company = db.execute(select(Company).where(Company.id == company_id, Company.organization_id == org_id)).scalar_one_or_none()
        if not company:
            raise NotFound("Company not found")
    else:
        raise NotFound("Either prospect_id or company_id is required")

    rec = EnrichmentRecord(
        organization_id=org_id,
        prospect_id=prospect.id if prospect else None,
        company_id=company.id if company else None,
        status="running",
        execution_id=execution_id,
        steps=[],
        field_results={},
        missing_fields=[],
    )
    db.add(rec)
    db.flush()

    steps: list[dict] = []
    field_results: dict = {}
    total_cost = 0.0
    is_simulated = False

    # Step 1: Existing database records
    t0 = time.monotonic()
    db_fields: list[str] = []
    if company:
        for f in TARGET_COMPANY_FIELDS:
            val = getattr(company, f, None)
            if val not in (None, "", []):
                src = (company.field_sources or {}).get(f, {})
                field_results[f] = {"value": val, "provider": src.get("provider", "database"), "confidence": src.get("confidence", 0.9)}
                db_fields.append(f)
    if contact:
        for f in TARGET_CONTACT_FIELDS:
            val = getattr(contact, f, None)
            if val not in (None, "", []):
                src = (contact.field_sources or {}).get(f, {})
                field_results[f"contact.{f}"] = {"value": val, "provider": src.get("provider", "database"), "confidence": src.get("confidence", 0.9)}
                db_fields.append(f"contact.{f}")
    steps.append({
        "provider": "database",
        "mode": "local",
        "status": "hit" if db_fields else "miss",
        "fields": db_fields,
        "duration_ms": int((time.monotonic() - t0) * 1000),
        "cost_usd": 0.0,
        "attempts": 1,
    })

    def _missing_company() -> list[str]:
        if not company:
            return []
        return [f for f in TARGET_COMPANY_FIELDS if getattr(company, f, None) in (None, "", [])]

    domain = company.domain if company else None

    # Step 2: Apollo
    if domain and (settings.sandbox or settings.apollo_api_key) and (_missing_company() or force_refresh or (contact and not contact.linkedin_url)):
        apollo = get_apollo()
        t0 = time.monotonic()
        step: dict = {"provider": "apollo", "mode": apollo.mode, "fields": [], "cost_usd": 0.0, "attempts": 1}
        if apollo.mode == "mock":
            is_simulated = True
        try:
            comp_data = apollo.enrich_company(domain)
            applied = _apply_fields(company, comp_data, f"apollo_{apollo.mode}" if apollo.mode == "mock" else "apollo",
                                    PROVIDER_CONFIDENCE["apollo"], field_results) if company else []
            if contact and (not contact.linkedin_url or not contact.job_title or not contact.seniority):
                pers_data = apollo.enrich_person(email=contact.email, first_name=contact.first_name,
                                                last_name=contact.last_name, domain=domain)
                applied += _apply_fields(contact, pers_data, f"apollo_{apollo.mode}" if apollo.mode == "mock" else "apollo",
                                         PROVIDER_CONFIDENCE["apollo"], field_results, prefix="contact.")
            step["status"] = "hit" if applied or comp_data else "miss"
            step["fields"] = applied
            step["cost_usd"] = apollo.cost_per_call
            total_cost += apollo.cost_per_call
        except ProviderError as exc:
            step["status"] = "rate_limited" if exc.kind == "rate_limited" else "error"
            step["error"] = exc.message
            step["attempts"] = getattr(exc, "attempts", 1)
        step["duration_ms"] = int((time.monotonic() - t0) * 1000)
        steps.append(step)

    # Step 3: Clay
    if domain and (settings.sandbox or settings.clay_webhook_url) and (_missing_company() or force_refresh):
        clay = get_clay()
        t0 = time.monotonic()
        step = {"provider": "clay", "mode": clay.mode, "fields": [], "cost_usd": 0.0, "attempts": 1}
        if clay.mode == "mock":
            is_simulated = True
        try:
            c_data = clay.enrich_company(domain, company_id=str(company.id) if company else None,
                                         prospect_id=str(prospect.id) if prospect else None)
            if c_data.get("__submitted__"):
                step["status"] = "submitted_async"
            else:
                applied = _apply_fields(company, c_data, f"clay_{clay.mode}" if clay.mode == "mock" else "clay",
                                        PROVIDER_CONFIDENCE["clay"], field_results) if company else []
                step["status"] = "hit" if applied or c_data else "miss"
                step["fields"] = applied
                step["cost_usd"] = clay.cost_per_call
                total_cost += clay.cost_per_call
        except ProviderError as exc:
            step["status"] = "error"
            step["error"] = exc.message
        step["duration_ms"] = int((time.monotonic() - t0) * 1000)
        steps.append(step)

    # Step 4: Permitted public website
    if domain and (settings.sandbox or settings.website_fetch_enabled) and (_missing_company() or force_refresh):
        reader = get_website_reader()
        t0 = time.monotonic()
        step = {"provider": "website", "mode": reader.mode, "fields": [], "cost_usd": 0.0, "attempts": 1}
        try:
            pages = reader.fetch_pages(domain, max_pages=4)
            if any(p.get("is_demo") for p in pages):
                is_simulated = True
            w_data = reader.extract_company_fields(pages)
            applied = _apply_fields(company, w_data, "website", PROVIDER_CONFIDENCE["website"], field_results) if company else []
            # Persist fetched public pages as SourceDocument for research
            if company:
                import hashlib
                for p in pages:
                    chash = hashlib.sha256(p["content"].encode()).hexdigest()
                    existing_doc = db.execute(
                        select(SourceDocument).where(SourceDocument.organization_id == org_id,
                                                     SourceDocument.company_id == company.id,
                                                     SourceDocument.url == p["url"])
                    ).scalar_one_or_none()
                    if existing_doc:
                        existing_doc.content = p["content"]
                        existing_doc.content_hash = chash
                        existing_doc.fetched_at = utcnow()
                    else:
                        db.add(SourceDocument(
                            organization_id=org_id, company_id=company.id, url=p["url"], title=p.get("title"),
                            doc_type=p.get("doc_type", "homepage"), published_at=p.get("published_at"),
                            content=p["content"], content_hash=chash, is_demo=bool(p.get("is_demo")),
                        ))
            step["status"] = "hit" if applied or pages else "miss"
            step["fields"] = applied
        except ProviderError as exc:
            step["status"] = "error"
            step["error"] = exc.message
        step["duration_ms"] = int((time.monotonic() - t0) * 1000)
        steps.append(step)

    # Normalize email status if contact present
    if contact and contact.email:
        contact.email_status = N.email_quality(contact.email, company.domain if company else None)

    missing = _missing_company()
    if contact:
        for f in TARGET_CONTACT_FIELDS:
            if getattr(contact, f, None) in (None, "", []):
                missing.append(f"contact.{f}")

    confs = [v["confidence"] for v in field_results.values() if isinstance(v, dict) and "confidence" in v]
    avg_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
    final_status = "enriched" if not missing else ("partial" if field_results else "failed")

    rec.status = final_status
    rec.steps = steps
    rec.field_results = field_results
    rec.missing_fields = missing
    rec.confidence = avg_conf
    rec.total_cost_usd = round(total_cost, 4)
    rec.is_simulated = is_simulated
    rec.completed_at = utcnow()

    if company:
        company.enrichment_status = final_status
        company.enrichment_confidence = avg_conf
    if prospect:
        prospect.enrichment_status = final_status
        if final_status in ("enriched", "partial") and not prospect.enriched_at:
            prospect.enriched_at = utcnow()
            if prospect.status == "new":
                prospect.status = "enriched"

    log_activity(
        db, org_id, "enrichment.completed",
        f"Enriched {company.name if company else contact.full_name} ({final_status}, confidence {avg_conf:.0%})",
        entity_type="enrichment", entity_id=rec.id, actor_id=actor_id,
        is_demo=bool((company and company.is_demo) or (prospect and prospect.is_demo)),
    )
    return rec
