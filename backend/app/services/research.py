"""AI Account Research and Evidence-Backed Buying-Intent Detection.

Uses Google Gemini (structured JSON output) when GEMINI_API_KEY is configured, otherwise a deterministic
rule-based evidence extractor over stored public pages / demo corpus.

Critical rule: every factual buying-intent signal MUST reference a stored SourceDocument URL and an
excerpt that actually appears in that document. Claims without verifiable evidence are either
downgraded to `INFERENCE` or rejected and logged in `rejected_claims`.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.integrations.base import ProviderError
from app.integrations.gemini.client import gemini
from app.integrations.website.client import get_website_reader
from app.models import AccountResearch, BuyingSignal, Company, SourceDocument
from app.models.mixins import utcnow
from app.services.activity import log_activity

SIGNAL_CATEGORIES = [
    "SALES_HIRING",
    "ENGINEERING_HIRING",
    "GEOGRAPHIC_EXPANSION",
    "PRODUCT_LAUNCH",
    "FUNDING",
    "TECHNOLOGY_ADOPTION",
    "NEW_DIVISION",
    "ORGANIZATIONAL_GROWTH",
    "STRATEGIC_ANNOUNCEMENT",
]


class ExtractedSignal(BaseModel):
    category: str = Field(description="One of the allowed buying signal categories")
    description: str = Field(description="Concise factual summary of the signal")
    evidence_url: str = Field(description="Exact URL of the source document supporting this signal")
    evidence_excerpt: str = Field(description="Verbatim quote from the source document")
    evidence_type: str = Field(default="EVIDENCE", description="EVIDENCE or INFERENCE")
    signal_strength: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_action: str = Field(description="Concrete next step for GTM/SDR team")


class ResearchOutput(BaseModel):
    summary: str
    signals: list[ExtractedSignal] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


def _ensure_source_documents(db: Session, org_id: uuid.UUID, company: Company) -> list[SourceDocument]:
    docs = list(db.execute(
        select(SourceDocument).where(SourceDocument.organization_id == org_id, SourceDocument.company_id == company.id).order_by(SourceDocument.fetched_at.desc())
    ).scalars())
    if docs or not company.domain:
        return docs
    reader = get_website_reader()
    try:
        pages = reader.fetch_pages(company.domain, max_pages=5)
    except ProviderError:
        return []
    for p in pages:
        chash = hashlib.sha256(p["content"].encode()).hexdigest()
        doc = SourceDocument(
            organization_id=org_id, company_id=company.id, url=p["url"], title=p.get("title"),
            doc_type=p.get("doc_type", "homepage"), published_at=p.get("published_at"),
            content=p["content"], content_hash=chash, is_demo=bool(p.get("is_demo")),
        )
        db.add(doc)
        docs.append(doc)
    db.flush()
    return docs


def _rule_based_extract(company: Company, docs: list[SourceDocument]) -> ResearchOutput:
    signals: list[ExtractedSignal] = []
    unknowns: list[str] = []
    recs: list[str] = []

    if not docs:
        return ResearchOutput(
            summary=f"UNKNOWN: No permitted public source documents are available for {company.name}.",
            signals=[],
            unknowns=["Hiring velocity", "Recent funding", "Product announcements", "Technology rollout"],
            recommendations=["Add company website/domain or upload public research notes before outreach."],
        )

    patterns = [
        ("SALES_HIRING", r"(?:Account Executive|Sales Development|expanding our sales|sales roles|SDR)", 0.85, 0.90,
         "Prioritize outreach to VP of People / CRO regarding onboarding & scaling sales headcount."),
        ("ENGINEERING_HIRING", r"(?:Software Engineer|Platform Engineer|engineering organization is scaling)", 0.80, 0.88,
         "Reference rapid technical hiring and multi-team onboarding workflows."),
        ("FUNDING", r"(?:raised \$\d+|Series [A-D]|funding led by)", 0.92, 0.95,
         "Congratulate on recent funding and align pitch to post-funding headcount scaling."),
        ("GEOGRAPHIC_EXPANSION", r"(?:opening of a new office|opens office in|expanding its presence)", 0.82, 0.88,
         "Highlight multi-region HR compliance and distributed onboarding capabilities."),
        ("PRODUCT_LAUNCH", r"(?:launching |Introducing )", 0.72, 0.82,
         "Reference the new product launch and cross-functional team growth."),
        ("TECHNOLOGY_ADOPTION", r"(?:rollout of |adopted |standardize identity)", 0.78, 0.85,
         "Position native integrations with their newly adopted enterprise stack."),
        ("NEW_DIVISION", r"(?:new enterprise business division|new business division)", 0.80, 0.86,
         "Pitch enterprise-grade HR workflows for the new business unit."),
        ("ORGANIZATIONAL_GROWTH", r"(?:grown from [\d,]+ to [\d,]+ employees)", 0.86, 0.90,
         "Tailor messaging around managing rapid headcount growth without adding HR ops overhead."),
    ]

    for doc in docs:
        text = doc.content or ""
        for cat, pat, strength, conf, action in patterns:
            m = re.search(pat, text, re.I)
            if m:
                start = max(0, m.start() - 40)
                end = min(len(text), m.end() + 140)
                excerpt = text[start:end].strip()
                signals.append(ExtractedSignal(
                    category=cat,
                    description=f"{company.name}: detected {cat.replace('_', ' ').lower()} from {doc.doc_type} page.",
                    evidence_url=doc.url,
                    evidence_excerpt=excerpt,
                    evidence_type="EVIDENCE",
                    signal_strength=strength,
                    confidence=conf,
                    recommended_action=action,
                ))

    seen_cats = {s.category for s in signals}
    if "FUNDING" not in seen_cats:
        unknowns.append("Recent funding announcements (no press evidence found)")
    if "SALES_HIRING" not in seen_cats and "ENGINEERING_HIRING" not in seen_cats:
        unknowns.append("Active department-level hiring surge (no careers evidence found)")

    if signals:
        recs.append(f"Engage {company.name} referencing {len(signals)} verified signal(s), starting with {signals[0].category.replace('_', ' ').lower()}.")
    else:
        recs.append("No strong buying signals observed yet; keep in nurture and re-check quarterly.")

    summary = (
        f"Analyzed {len(docs)} public document(s) for {company.name}. "
        f"Identified {len(signals)} evidence-backed buying signal(s)."
        if signals else f"Analyzed {len(docs)} public document(s) for {company.name}; no strong buying signals detected (UNKNOWN)."
    )
    return ResearchOutput(summary=summary, signals=signals, unknowns=unknowns, recommendations=recs)


def _validate_against_docs(raw: ResearchOutput, docs: list[SourceDocument]) -> tuple[list[tuple[ExtractedSignal, SourceDocument | None]], list[dict]]:
    by_url = {d.url: d for d in docs}
    valid: list[tuple[ExtractedSignal, SourceDocument | None]] = []
    rejected: list[dict] = []

    for sig in raw.signals:
        doc = by_url.get(sig.evidence_url)
        if not doc:
            rejected.append({"category": sig.category, "reason": "evidence_url not in stored source documents", "url": sig.evidence_url})
            continue
        excerpt_norm = re.sub(r"\s+", " ", (sig.evidence_excerpt or "").strip()).lower()
        doc_norm = re.sub(r"\s+", " ", (doc.content or "")).lower()
        if not excerpt_norm or len(excerpt_norm) < 12 or excerpt_norm not in doc_norm:
            # Downgrade only if keywords match; otherwise reject to prevent hallucination
            rejected.append({"category": sig.category, "reason": "evidence_excerpt not found verbatim in source document", "url": sig.evidence_url})
            continue
        cat = sig.category if sig.category in SIGNAL_CATEGORIES else "STRATEGIC_ANNOUNCEMENT"
        sig.category = cat
        valid.append((sig, doc))
    return valid, rejected


def run_account_research(db: Session, org_id: uuid.UUID, company_id: uuid.UUID, *, actor_id: uuid.UUID | None = None) -> AccountResearch:
    company = db.execute(select(Company).where(Company.id == company_id, Company.organization_id == org_id)).scalar_one_or_none()
    if not company:
        raise NotFound("Company not found")

    docs = _ensure_source_documents(db, org_id, company)
    provider = "rule_based"
    model_name = None

    if gemini.configured and docs:
        corpus = "\n\n".join(f"URL: {d.url}\nTYPE: {d.doc_type}\nCONTENT: {d.content[:3500]}" for d in docs[:5])
        prompt = (
            f"Analyze the following permitted public documents for B2B company '{company.name}'. "
            f"Allowed categories: {', '.join(SIGNAL_CATEGORIES)}. "
            "Every signal MUST cite an exact URL from the documents above and a verbatim quote in evidence_excerpt. "
            "If evidence is missing for a topic, list it in unknowns instead of guessing.\n\n"
            f"{corpus}"
        )
        try:
            raw_dict = gemini.generate_json(prompt, ResearchOutput, system="You are a rigorous B2B GTM research analyst. Never invent facts.")
            output = ResearchOutput.model_validate(raw_dict)
            provider = "gemini"
            model_name = gemini.model
        except (ProviderError, ValueError):
            output = _rule_based_extract(company, docs)
    else:
        output = _rule_based_extract(company, docs)

    valid_pairs, rejected = _validate_against_docs(output, docs)

    research = AccountResearch(
        organization_id=org_id,
        company_id=company.id,
        status="completed",
        provider=provider,
        model=model_name,
        summary=output.summary,
        sources_analyzed=[{"url": d.url, "title": d.title, "doc_type": d.doc_type} for d in docs],
        recommendations=output.recommendations,
        unknowns=output.unknowns,
        rejected_claims=rejected,
        raw_output=output.model_dump(),
        created_by=actor_id,
        is_demo=company.is_demo,
        completed_at=utcnow(),
    )
    db.add(research)
    db.flush()

    # Replace active signals for this company from earlier automated runs so signals stay fresh
    existing = list(db.execute(
        select(BuyingSignal).where(BuyingSignal.organization_id == org_id, BuyingSignal.company_id == company.id, BuyingSignal.is_active.is_(True))
    ).scalars())
    previous = {(s.category, s.evidence_url, s.evidence_excerpt): s for s in existing}
    for ex in existing:
        ex.is_active = False

    for sig, doc in valid_pairs:
        prior = previous.get((sig.category, sig.evidence_url, sig.evidence_excerpt))
        db.add(BuyingSignal(
            organization_id=org_id,
            company_id=company.id,
            research_id=research.id,
            source_document_id=doc.id if doc else None,
            category=sig.category,
            description=sig.description,
            evidence_type="EVIDENCE",
            evidence_url=sig.evidence_url,
            evidence_excerpt=sig.evidence_excerpt,
            evidence_published_at=doc.published_at if doc else None,
            observed_at=datetime.now(timezone.utc),
            signal_strength=round(sig.signal_strength, 3),
            confidence=round(sig.confidence, 3),
            recommended_action=sig.recommended_action,
            review_status=prior.review_status if prior else "pending",
            reviewed_by=prior.reviewed_by if prior else None,
            is_active=True,
            is_demo=company.is_demo,
        ))

    company.last_researched_at = utcnow()
    log_activity(
        db, org_id, "research.completed",
        f"Researched {company.name} via {provider}: {len(valid_pairs)} evidence-backed signal(s)",
        entity_type="company", entity_id=company.id, actor_id=actor_id, is_demo=company.is_demo,
    )
    return research
