"""Idempotent demo workspace seeder.

Creates a realistic HRTech SaaS GTM workspace with:
- Demo user (`demo@revenueengine.example` / `DemoEngine2026!`)
- Default HRTech ICP profile
- 60 fictional companies + 120 fictional contacts/prospects
- Evidence-backed buying signals, enrichment records, lead scores, trained ML model
- 3 outbound campaigns, approved/pending/sent drafts, simulated Smartlead events
- Simulated HubSpot CRM sync records, deals, opportunities, revenue events
- 2 A/B experiments with assignments & statistical results
- Workflow catalog & sample automation executions

All demo records have `is_demo=True` and use `.example` domains.
"""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.demo.dataset import demo_universe
from app.models import (
    AccountResearch, AutomationExecution, BuyingSignal, CRMSyncRecord, Campaign, Company, Contact,
    Deal, EmailApproval, EmailDraft, EnrichmentRecord, Experiment, ExperimentAssignment,
    Opportunity, Organization, OrganizationMember, OutboundEvent, Prospect, ProspectSource,
    RevenueEvent, SourceDocument, User,
)
from app.services.activity import log_activity
from app.services.analytics import compute_experiment_stats
from app.services.automation import ensure_default_workflows
from app.services.icp import create_default_icp
from app.services.scoring import calculate_score, train_conversion_model

DEMO_EMAIL = "demo@revenueengine.example"
DEMO_PASSWORD = "DemoEngine2026!"
DEMO_ORG_SLUG = "hrpulse-demo"


def seed_demo_workspace(db: Session) -> dict:
    existing_org = db.execute(select(Organization).where(Organization.slug == DEMO_ORG_SLUG)).scalar_one_or_none()
    if existing_org:
        return {"status": "already_seeded", "organization_id": str(existing_org.id), "demo_email": DEMO_EMAIL}

    rng = random.Random(2026)
    now = datetime.now(timezone.utc)

    user = db.execute(select(User).where(User.email == DEMO_EMAIL)).scalar_one_or_none()
    if not user:
        user = User(
            email=DEMO_EMAIL,
            full_name="Alex Rivera (Demo GTM Engineer)",
            hashed_password=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        db.flush()

    org = Organization(
        name="HRPulse Cloud (Demo Workspace)",
        slug=DEMO_ORG_SLUG,
        website="https://hrpulse.example",
        industry="HR Management Software",
        product_name="HRPulse",
        product_description="Unified HRIS, automated onboarding, performance reviews, and multi-country compliance for mid-market teams.",
        value_proposition="cut onboarding time by 60% and automate HR compliance across distributed teams",
        is_demo=True,
        settings={"auto_crm_sync": False, "daily_send_limit": 50, "demo_mode": True},
    )
    db.add(org)
    db.flush()

    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"))
    icp = create_default_icp(db, org.id, active=True)
    ensure_default_workflows(db, org.id)

    universe = [c for c in demo_universe() if c.in_seed]
    prospects: list[Prospect] = []

    for idx, dc in enumerate(universe):
        # Leave last 10 companies partially enriched so user can test enrichment & research live
        pre_enriched = idx < 50
        comp = Company(
            organization_id=org.id,
            name=dc.name,
            domain=dc.domain,
            website=f"https://{dc.domain}",
            industry=dc.industry if pre_enriched else None,
            employee_count=dc.employee_count if pre_enriched else None,
            estimated_revenue=dc.estimated_revenue if pre_enriched else None,
            headquarters=dc.headquarters if pre_enriched else None,
            country=dc.country if pre_enriched else None,
            description=dc.description if pre_enriched else None,
            technologies=list(dc.technologies) if pre_enriched else [],
            funding_stage=dc.funding_stage if pre_enriched else None,
            growth_stage=dc.growth_stage if pre_enriched else None,
            open_roles=dc.open_roles if pre_enriched else None,
            linkedin_url=dc.linkedin_url if pre_enriched else None,
            enrichment_status="enriched" if pre_enriched else "pending",
            enrichment_confidence=0.87 if pre_enriched else None,
            field_sources={
                "industry": {"provider": "apollo_mock", "confidence": 0.85},
                "estimated_revenue": {"provider": "clay_mock", "confidence": 0.88},
                "technologies": {"provider": "clay_mock", "confidence": 0.88},
                "open_roles": {"provider": "website", "confidence": 0.78},
            } if pre_enriched else {},
            last_researched_at=now - timedelta(days=rng.randint(1, 14)) if pre_enriched else None,
            is_demo=True,
        )
        db.add(comp)
        db.flush()

        # Store source documents & buying signals for pre-enriched companies
        if pre_enriched:
            docs = []
            for p in dc.pages:
                sd = SourceDocument(
                    organization_id=org.id, company_id=comp.id, url=p.url, title=p.title, doc_type=p.doc_type,
                    published_at=p.published_at, content=p.content,
                    content_hash=hashlib.sha256(p.content.encode()).hexdigest(), is_demo=True,
                )
                db.add(sd)
                docs.append(sd)
            db.flush()

            ar = AccountResearch(
                organization_id=org.id, company_id=comp.id, status="completed", provider="rule_based",
                summary=f"Analyzed {len(docs)} public page(s) for {dc.name} (DEMO DATA).",
                sources_analyzed=[{"url": d.url, "title": d.title, "doc_type": d.doc_type} for d in docs],
                recommendations=[f"Prioritize outreach referencing {dc.true_signals[0].replace('_', ' ').lower()}." if dc.true_signals else "Monitor quarterly."],
                unknowns=[], rejected_claims=[], created_by=user.id, is_demo=True, completed_at=now,
            )
            db.add(ar)
            db.flush()

            for sig_cat in dc.true_signals[:3]:
                # Pick matching page excerpt
                doc = next((d for d in docs if d.doc_type in ("careers", "press", "blog", "about")), docs[0])
                excerpt = doc.content[:180]
                db.add(BuyingSignal(
                    organization_id=org.id, company_id=comp.id, research_id=ar.id, source_document_id=doc.id,
                    category=sig_cat,
                    description=f"{dc.name}: {sig_cat.replace('_', ' ').lower()} observed on {doc.doc_type} page.",
                    evidence_type="EVIDENCE", evidence_url=doc.url, evidence_excerpt=excerpt,
                    evidence_published_at=doc.published_at, observed_at=now - timedelta(days=rng.randint(1, 20)),
                    signal_strength=round(rng.uniform(0.72, 0.94), 2), confidence=round(rng.uniform(0.82, 0.95), 2),
                    recommended_action=f"Reference {sig_cat.replace('_', ' ').lower()} in personalized outreach.",
                    review_status="confirmed" if rng.random() < 0.6 else "pending",
                    is_active=True, is_demo=True,
                ))

        for c_idx, ct_data in enumerate(dc.contacts):
            ct = Contact(
                organization_id=org.id, company_id=comp.id,
                first_name=ct_data.first_name, last_name=ct_data.last_name,
                full_name=f"{ct_data.first_name} {ct_data.last_name}",
                job_title=ct_data.job_title, seniority=ct_data.seniority, department=ct_data.department,
                email=ct_data.email, email_status="valid", linkedin_url=ct_data.linkedin_url,
                location=ct_data.location, is_demo=True,
                field_sources={"email": {"provider": "apollo_mock", "confidence": 0.85}},
            )
            db.add(ct)
            db.flush()

            p = Prospect(
                organization_id=org.id, contact_id=ct.id, company_id=comp.id, icp_profile_id=icp.id,
                status="enriched" if pre_enriched else "new",
                enrichment_status="enriched" if pre_enriched else "pending",
                discovery_source=rng.choice(["apollo_mock", "csv", "manual"]),
                enriched_at=(now - timedelta(days=rng.randint(5, 30))) if pre_enriched else None,
                is_demo=True,
            )
            db.add(p)
            db.flush()
            db.add(ProspectSource(organization_id=org.id, prospect_id=p.id, source_type=p.discovery_source,
                                  source_ref="demo-seed", raw_record={"company": dc.name}))
            if pre_enriched and c_idx == 0:
                db.add(EnrichmentRecord(
                    organization_id=org.id, prospect_id=p.id, company_id=comp.id, status="enriched",
                    steps=[
                        {"provider": "database", "mode": "local", "status": "miss", "fields": [], "duration_ms": 2, "cost_usd": 0.0, "attempts": 1},
                        {"provider": "apollo", "mode": "mock", "status": "hit", "fields": ["industry", "employee_count", "headquarters"], "duration_ms": 18, "cost_usd": 0.03, "attempts": 1},
                        {"provider": "clay", "mode": "mock", "status": "hit", "fields": ["estimated_revenue", "technologies", "funding_stage"], "duration_ms": 24, "cost_usd": 0.05, "attempts": 1},
                        {"provider": "website", "mode": "mock", "status": "hit", "fields": ["description", "open_roles"], "duration_ms": 12, "cost_usd": 0.0, "attempts": 1},
                    ],
                    field_results={"industry": {"value": dc.industry, "provider": "apollo_mock", "confidence": 0.85},
                                   "estimated_revenue": {"value": dc.estimated_revenue, "provider": "clay_mock", "confidence": 0.88}},
                    missing_fields=[], confidence=0.87, total_cost_usd=0.08, is_simulated=True, completed_at=now,
                ))
            prospects.append(p)

    db.flush()

    # Score pre-enriched prospects
    for p in prospects[:100]:
        calculate_score(db, org.id, p.id, icp_id=icp.id, actor_id=user.id)
    db.flush()

    # Train initial ML model (explicitly labelled simulated) and re-score top 30
    train_conversion_model(db, org.id, use_simulated_if_sparse=True)

    # Campaigns
    c1 = Campaign(organization_id=org.id, name="Q4 HR Leaders — Rapid Hiring Signal", status="active",
                  icp_profile_id=icp.id, value_proposition="Cut onboarding time by 60% during hiring surges",
                  provider="smartlead_simulated", spend_usd=1250.0, is_demo=True)
    c2 = Campaign(organization_id=org.id, name="Series B/C People Ops Expansion", status="active",
                  icp_profile_id=icp.id, value_proposition="Automate multi-region HR compliance",
                  provider="smartlead_simulated", spend_usd=890.0, is_demo=True)
    c3 = Campaign(organization_id=org.id, name="Multi-Office Enterprise Nurture", status="paused",
                  icp_profile_id=icp.id, value_proposition="Consolidate fragmented HR tools into one platform",
                  provider="smartlead_simulated", spend_usd=420.0, is_demo=True)
    db.add_all([c1, c2, c3])
    db.flush()
    campaigns = [c1, c2, c3]

    # Funnel progression on top qualified prospects (CRM sync, drafts, outbound events, opportunities, revenue)
    qualified = [p for p in prospects if p.priority in ("high", "medium")]
    for i, p in enumerate(qualified[:42]):
        camp = campaigns[i % 2]
        p.crm_synced_at = now - timedelta(days=rng.randint(3, 25))
        p.status = "crm_synced"
        db.add(CRMSyncRecord(
            organization_id=org.id, prospect_id=p.id, company_id=p.company_id,
            object_type="contact", operation="create", status="success" if i != 7 else "failed",
            provider="hubspot_simulated", external_id=f"sim-contact-{i:04d}" if i != 7 else None,
            error_message="Simulated rate-limit test error" if i == 7 else None,
            triggered_by="manual", is_demo=True,
        ))

        draft_status = "sent" if i < 28 else ("approved" if i < 34 else "pending_approval")
        draft = EmailDraft(
            organization_id=org.id, campaign_id=camp.id, prospect_id=p.id, step_type="initial",
            variant="treatment" if i % 2 == 0 else "control",
            subject=f"{p.company.name if p.company else 'Your team'} + HRPulse: scaling onboarding",
            opening=f"Noticed {p.company.name if p.company else 'your team'}'s recent hiring growth.",
            body=f"Hi {p.contact.first_name},\n\nAs {p.contact.job_title}, scaling onboarding smoothly matters. HRPulse helps teams cut onboarding time by 60%.\n\nOpen to a 15-min chat?",
            value_proposition=camp.value_proposition, call_to_action="Open to a 15-min chat?",
            personalization_evidence=[], generator="template", status=draft_status, version=1,
            sent_at=(now - timedelta(days=rng.randint(1, 20))) if draft_status == "sent" else None,
            is_demo=True,
        )
        db.add(draft)
        db.flush()

        if draft_status in ("approved", "sent"):
            p.outreach_approved_at = now - timedelta(days=rng.randint(2, 22))
            db.add(EmailApproval(organization_id=org.id, draft_id=draft.id, decision="approved", draft_version=1, reviewer_id=user.id))

        if draft_status == "sent":
            p.contacted_at = draft.sent_at
            p.status = "contacted"
            db.add(OutboundEvent(
                organization_id=org.id, campaign_id=camp.id, prospect_id=p.id, draft_id=draft.id,
                event_type="sent", provider="smartlead_simulated", provider_event_id=f"sim-sent-{i}",
                is_simulated=True, occurred_at=draft.sent_at,
            ))
            if i < 18:
                db.add(OutboundEvent(
                    organization_id=org.id, campaign_id=camp.id, prospect_id=p.id, draft_id=draft.id,
                    event_type="opened", provider="smartlead_simulated", provider_event_id=f"sim-open-{i}",
                    is_simulated=True, occurred_at=draft.sent_at + timedelta(hours=6),
                ))
            if i < 12:
                ev_t = "positive_reply" if i < 9 else "replied"
                p.replied_at = draft.sent_at + timedelta(days=2)
                p.status = "replied"
                db.add(OutboundEvent(
                    organization_id=org.id, campaign_id=camp.id, prospect_id=p.id, draft_id=draft.id,
                    event_type=ev_t, provider="smartlead_simulated", provider_event_id=f"sim-rep-{i}",
                    is_simulated=True, occurred_at=p.replied_at,
                ))
            if i < 8:
                p.meeting_booked_at = draft.sent_at + timedelta(days=4)
                p.status = "meeting_booked"
                db.add(OutboundEvent(
                    organization_id=org.id, campaign_id=camp.id, prospect_id=p.id, draft_id=draft.id,
                    event_type="meeting_booked", provider="smartlead_simulated", provider_event_id=f"sim-mtg-{i}",
                    is_simulated=True, occurred_at=p.meeting_booked_at,
                ))
            if i < 6:
                p.opportunity_at = draft.sent_at + timedelta(days=6)
                stage = ["closed_won", "closed_won", "negotiation", "proposal", "demo", "closed_lost"][i]
                amt = float([48000, 62000, 54000, 36000, 28000, 32000][i])
                if stage == "closed_won":
                    p.outcome = "won"
                    p.closed_at = now - timedelta(days=2)
                elif stage == "closed_lost":
                    p.outcome = "lost"
                    p.closed_at = now - timedelta(days=3)
                deal = Deal(organization_id=org.id, prospect_id=p.id, company_id=p.company_id,
                            name=f"{p.company.name if p.company else p.contact.full_name} — HRPulse",
                            stage=stage, amount=amt, external_id=f"sim-deal-{i}", provider="hubspot_simulated", is_demo=True)
                db.add(deal)
                db.flush()
                opp = Opportunity(
                    organization_id=org.id, company_id=p.company_id, prospect_id=p.id, campaign_id=camp.id,
                    deal_id=deal.id, name=deal.name, stage=stage, amount=amt, source=camp.name,
                    lost_reason="Timing / budget freeze" if stage == "closed_lost" else None,
                    closed_at=p.closed_at, is_demo=True,
                )
                db.add(opp)
                db.flush()
                db.add(RevenueEvent(
                    organization_id=org.id, opportunity_id=opp.id, campaign_id=camp.id,
                    event_type="closed_won" if stage == "closed_won" else ("closed_lost" if stage == "closed_lost" else "pipeline_created"),
                    amount=amt, is_demo=True,
                ))

    # A/B Experiment
    exp = Experiment(
        organization_id=org.id,
        name="Signal-Specific Opening vs Generic Role Pitch",
        hypothesis="Referencing a verified hiring/funding signal in the first sentence increases positive reply rate by >= 8pp.",
        campaign_id=c1.id,
        control_label="Generic Role Pitch",
        treatment_label="Evidence-Backed Signal Opening",
        success_metric="positive_reply_rate",
        status="running",
        started_at=now - timedelta(days=14),
        is_demo=True,
    )
    db.add(exp)
    db.flush()
    for idx, p in enumerate(qualified[:28]):
        db.add(ExperimentAssignment(experiment_id=exp.id, prospect_id=p.id, variant="treatment" if idx % 2 == 0 else "control"))
    db.flush()
    compute_experiment_stats(db, org.id, exp.id)

    # Sample automation executions (including 1 failed execution so user can test Retry immediately)
    for wf_key, st, err, dur in [
        ("prospect_enrichment", "succeeded", None, 412),
        ("ai_account_research", "succeeded", None, 890),
        ("lead_scoring", "succeeded", None, 215),
        ("crm_synchronization", "failed", "Simulated transient timeout from CRM gateway (click Retry to re-run)", 1205),
    ]:
        db.add(AutomationExecution(
            organization_id=org.id, workflow_key=wf_key, status=st, executor="internal",
            trigger_source="seed", input={"prospect_id": str(prospects[0].id)},
            output={"ok": st == "succeeded"}, error=err, duration_ms=dur,
            started_at=now - timedelta(minutes=15), finished_at=now - timedelta(minutes=14), is_demo=True,
        ))

    log_activity(db, org.id, "demo.seeded", "Initialized HRTech SaaS demo workspace (DEMO DATA)", is_demo=True)
    db.commit()
    return {"status": "seeded", "organization_id": str(org.id), "demo_email": DEMO_EMAIL}
