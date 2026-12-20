from __future__ import annotations

import uuid
from hashlib import sha256
from pydantic import BaseModel, Field, HttpUrl

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.deps import Ctx, get_ctx, writer
from app.core.errors import AppError, Conflict, NotFound
from app.models import AccountResearch, BuyingSignal, Company, Contact, SourceDocument
from app.schemas import SignalReviewRequest
from app.services.research import run_account_research

router = APIRouter(tags=["research"])


def _ser_signal(s: BuyingSignal) -> dict:
    return {
        "id": str(s.id),
        "company_id": str(s.company_id),
        "category": s.category,
        "description": s.description,
        "evidence_type": s.evidence_type,
        "evidence_url": s.evidence_url,
        "evidence_excerpt": s.evidence_excerpt,
        "evidence_published_at": s.evidence_published_at,
        "observed_at": s.observed_at,
        "signal_strength": s.signal_strength,
        "confidence": s.confidence,
        "recommended_action": s.recommended_action,
        "review_status": s.review_status,
        "is_active": s.is_active,
        "is_demo": s.is_demo,
    }


def _ser_research(r: AccountResearch) -> dict:
    return {
        "id": str(r.id),
        "company_id": str(r.company_id),
        "status": r.status,
        "provider": r.provider,
        "model": r.model,
        "summary": r.summary,
        "sources_analyzed": r.sources_analyzed,
        "recommendations": r.recommendations,
        "unknowns": r.unknowns,
        "rejected_claims": r.rejected_claims,
        "is_demo": r.is_demo,
        "started_at": r.started_at,
        "completed_at": r.completed_at,
    }


@router.get("/companies")
def list_companies(search: str | None = None, ctx: Ctx = Depends(get_ctx)):
    q = select(Company).where(Company.organization_id == ctx.org_id)
    if search:
        q = q.where(Company.name.ilike(f"%{search}%"))
    rows = ctx.db.execute(q.order_by(Company.name.asc()).limit(200)).scalars().all()
    return {
        "items": [
            {
                "id": str(c.id), "name": c.name, "domain": c.domain, "website": c.website,
                "industry": c.industry, "employee_count": c.employee_count, "estimated_revenue": c.estimated_revenue,
                "headquarters": c.headquarters, "country": c.country, "technologies": c.technologies,
                "funding_stage": c.funding_stage, "growth_stage": c.growth_stage, "open_roles": c.open_roles,
                "description": c.description, "enrichment_status": c.enrichment_status,
                "enrichment_confidence": c.enrichment_confidence, "last_researched_at": c.last_researched_at,
                "is_demo": c.is_demo,
            } for c in rows
        ]
    }


@router.post("/research/{company_id}", status_code=201)
def trigger_research(company_id: uuid.UUID, ctx: Ctx = Depends(writer)):
    ar = run_account_research(ctx.db, ctx.org_id, company_id, actor_id=ctx.user.id)
    ctx.db.commit()
    ctx.db.refresh(ar)
    sigs = ctx.db.execute(select(BuyingSignal).where(BuyingSignal.research_id == ar.id)).scalars().all()
    return {"research": _ser_research(ar), "signals": [_ser_signal(s) for s in sigs]}


@router.get("/research/{company_id}")
def get_company_intelligence(company_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    c = ctx.db.execute(select(Company).where(Company.id == company_id, Company.organization_id == ctx.org_id)).scalar_one_or_none()
    if not c:
        raise NotFound("Company not found")
    contacts = ctx.db.execute(select(Contact).where(Contact.company_id == c.id, Contact.organization_id == ctx.org_id)).scalars().all()
    signals = ctx.db.execute(
        select(BuyingSignal).where(BuyingSignal.company_id == c.id, BuyingSignal.organization_id == ctx.org_id, BuyingSignal.is_active.is_(True))
        .order_by(BuyingSignal.signal_strength.desc())
    ).scalars().all()
    history = ctx.db.execute(
        select(AccountResearch).where(AccountResearch.company_id == c.id, AccountResearch.organization_id == ctx.org_id)
        .order_by(AccountResearch.started_at.desc())
    ).scalars().all()
    docs = ctx.db.execute(select(SourceDocument).where(SourceDocument.company_id == c.id, SourceDocument.organization_id == ctx.org_id)).scalars().all()
    return {
        "company": {
            "id": str(c.id), "name": c.name, "domain": c.domain, "website": c.website, "industry": c.industry,
            "employee_count": c.employee_count, "estimated_revenue": c.estimated_revenue, "headquarters": c.headquarters,
            "country": c.country, "description": c.description, "technologies": c.technologies,
            "funding_stage": c.funding_stage, "growth_stage": c.growth_stage, "open_roles": c.open_roles,
            "enrichment_status": c.enrichment_status, "field_sources": c.field_sources, "is_demo": c.is_demo,
        },
        "contacts": [{"id": str(ct.id), "full_name": ct.full_name, "job_title": ct.job_title, "email": ct.email, "linkedin_url": ct.linkedin_url} for ct in contacts],
        "signals": [_ser_signal(s) for s in signals],
        "research_history": [_ser_research(r) for r in history],
        "source_documents": [{"id": str(d.id), "url": d.url, "title": d.title, "doc_type": d.doc_type, "fetched_at": d.fetched_at} for d in docs],
    }


@router.get("/signals")
def list_signals(category: str | None = None, company_id: uuid.UUID | None = None, ctx: Ctx = Depends(get_ctx)):
    q = select(BuyingSignal, Company.name).join(Company, BuyingSignal.company_id == Company.id).where(
        BuyingSignal.organization_id == ctx.org_id, BuyingSignal.is_active.is_(True)
    )
    if category:
        q = q.where(BuyingSignal.category == category)
    if company_id:
        q = q.where(BuyingSignal.company_id == company_id)
    rows = ctx.db.execute(q.order_by(BuyingSignal.signal_strength.desc()).limit(100)).all()
    return {"items": [{**_ser_signal(s), "company_name": cname} for s, cname in rows]}


@router.post("/signals/{signal_id}/review")
def review_signal(signal_id: uuid.UUID, body: SignalReviewRequest, ctx: Ctx = Depends(writer)):
    sig = ctx.db.execute(select(BuyingSignal).where(BuyingSignal.id == signal_id, BuyingSignal.organization_id == ctx.org_id)).scalar_one_or_none()
    if not sig:
        raise NotFound("Buying signal not found")
    sig.review_status = body.review_status
    sig.reviewed_by = ctx.user.id
    ctx.db.commit()
    return _ser_signal(sig)




class ResearchSource(BaseModel):
    url: HttpUrl
    content: str = Field(min_length=40, max_length=20000)


@router.post("/research/{company_id}/sources", status_code=201)
def attach_source(company_id: uuid.UUID, body: ResearchSource, ctx: Ctx = Depends(writer)):
    """Record user-provided evidence without dereferencing remote URLs."""
    company = ctx.db.scalar(select(Company).where(Company.organization_id == ctx.org_id,
                                                Company.id == company_id).with_for_update())
    if not company:
        raise NotFound("Company not found")
    url = str(body.url)
    if (body.url.scheme != "https" or body.url.username or body.url.password
            or len(url) > 800 or len(body.content.strip()) < 40):
        raise AppError("Provide a public HTTPS URL and at least 40 characters of source text")
    if ctx.db.scalar(select(SourceDocument.id).where(SourceDocument.company_id == company.id,
                                                      SourceDocument.url == url)):
        raise Conflict("This URL is already recorded")
    doc = SourceDocument(organization_id=ctx.org_id, company_id=company.id, url=url,
                         title=body.url.host, content=body.content, is_demo=ctx.org.is_demo,
                         content_hash=sha256(body.content.encode()).hexdigest())
    ctx.db.add(doc)
    ctx.db.commit()
    return {"id": str(doc.id)}
