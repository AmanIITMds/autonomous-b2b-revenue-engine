"""Personalized Outbound Engine with Mandatory Human Approval and Compliance Safeguards."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ComplianceBlocked, Conflict, NotFound
from app.core.security import unsubscribe_token
from app.integrations.base import ProviderError
from app.integrations.gemini.client import gemini
from app.integrations.smartlead.client import get_smartlead
from app.models import (
    BuyingSignal, Campaign, EmailApproval, EmailDraft, Organization, OutboundEvent, Prospect, SuppressionEntry,
)
from app.models.mixins import utcnow
from app.services.activity import log_activity


class GeneratedEmail(BaseModel):
    subject: str
    opening: str
    body: str
    value_proposition: str
    call_to_action: str


def _is_suppressed(db: Session, org_id: uuid.UUID, email: str | None) -> str | None:
    if not email:
        return "Prospect has no email address"
    e = email.lower()
    dom = e.split("@", 1)[1] if "@" in e else ""
    hit = db.execute(
        select(SuppressionEntry).where(
            SuppressionEntry.organization_id == org_id,
            SuppressionEntry.value.in_([e, f"@{dom}"]),
        )
    ).scalar_one_or_none()
    if hit:
        return f"Suppressed ({hit.reason}): {hit.value}"
    return None


def _compose_template(org: Organization, prospect: Prospect, signals: list[BuyingSignal], step_type: str,
                      campaign: Campaign | None) -> tuple[GeneratedEmail, list[dict]]:
    c = prospect.company
    ct = prospect.contact
    first = ct.first_name or ct.full_name.split()[0]
    comp_name = c.name if c else "your team"
    title = ct.job_title or "People leader"
    prod = org.product_name or "our HR Management platform"
    val_prop = (campaign.value_proposition if campaign and campaign.value_proposition else None) or org.value_proposition or (
        "automate onboarding, performance workflows, and compliance as headcount scales"
    )

    ev_list = []
    if signals:
        top = signals[0]
        opening = f"Noticed {comp_name}'s recent {top.category.replace('_', ' ').lower()} ({top.evidence_excerpt[:90]}...)."
        ev_list.append({"category": top.category, "url": top.evidence_url, "excerpt": top.evidence_excerpt})
    else:
        opening = f"I've been following {comp_name}'s growth in {c.industry if c and c.industry else 'your space'}."

    if step_type == "follow_up_1":
        subject = f"Re: Scaling HR ops at {comp_name}"
        body = (
            f"Hi {first},\n\nFollowing up briefly on my note regarding {comp_name}. "
            f"For {title}s at ~{c.employee_count if c and c.employee_count else 'growing'} person teams, "
            f"{prod} helps {val_prop}.\n\nOpen to a 15-minute walkthrough next week?\n"
        )
    elif step_type == "follow_up_2":
        subject = f"Quick question for {comp_name}"
        body = (
            f"Hi {first},\n\nShould I circle back next quarter, or is streamlining HR workflows on {comp_name}'s roadmap this half?\n"
        )
    elif step_type == "linkedin":
        subject = f"LinkedIn note — {comp_name}"
        body = (
            f"Hi {first} — {opening} Would love to connect and share how similar teams streamline HR ops with {prod}."
        )
    else:
        subject = f"{comp_name} + {prod}: scaling people operations"
        body = (
            f"Hi {first},\n\n{opening}\n\n"
            f"As {title} at {comp_name}, keeping onboarding and people ops effortless during growth is critical. "
            f"Teams use {prod} to {val_prop}.\n\n"
            f"Would you be open to a quick 15-minute chat to see if this fits {comp_name}'s priorities?\n"
        )

    cta = "Open to a 15-minute walkthrough next week?"
    return GeneratedEmail(subject=subject, opening=opening, body=body, value_proposition=val_prop, call_to_action=cta), ev_list


def generate_draft(
    db: Session,
    org: Organization,
    prospect_id: uuid.UUID,
    *,
    campaign_id: uuid.UUID | None = None,
    step_type: str = "initial",
    variant: str | None = None,
    actor_id: uuid.UUID | None = None,
) -> EmailDraft:
    prospect = db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == org.id)).scalar_one_or_none()
    if not prospect:
        raise NotFound("Prospect not found")
    campaign = db.get(Campaign, campaign_id) if campaign_id else None

    signals = []
    if prospect.company_id:
        signals = list(db.execute(
            select(BuyingSignal).where(
                BuyingSignal.organization_id == org.id,
                BuyingSignal.company_id == prospect.company_id,
                BuyingSignal.is_active.is_(True),
                BuyingSignal.review_status != "rejected",
            ).order_by(BuyingSignal.signal_strength.desc())
        ).scalars())

    generator = "template"
    ev_list = [{"category": s.category, "url": s.evidence_url, "excerpt": s.evidence_excerpt} for s in signals[:3]]

    if gemini.configured:
        c = prospect.company
        ct = prospect.contact
        sig_txt = "\n".join(f"- [{s.category}] {s.description} (Evidence: {s.evidence_excerpt})" for s in signals[:3]) or "None observed."
        prompt = (
            f"Write a concise, respectful B2B {step_type} outreach message.\n"
            f"Sender product: {org.product_name or 'HR Management SaaS'} — {org.value_proposition or ''}\n"
            f"Prospect: {ct.full_name}, {ct.job_title or 'Executive'} at {c.name if c else 'Company'} "
            f"({c.industry if c else ''}, {c.employee_count if c else ''} employees).\n"
            f"Verified buying signals (DO NOT invent any other facts):\n{sig_txt}\n"
            f"Campaign guidelines: {campaign.messaging_guidelines if campaign else 'Direct, helpful, zero hype.'}"
        )
        try:
            raw = gemini.generate_json(prompt, GeneratedEmail, system="You are a senior B2B SDR. Never fabricate facts or relationships.")
            gen = GeneratedEmail.model_validate(raw)
            generator = "gemini"
        except ProviderError:
            gen, ev_list = _compose_template(org, prospect, signals, step_type, campaign)
    else:
        gen, ev_list = _compose_template(org, prospect, signals, step_type, campaign)

    draft = EmailDraft(
        organization_id=org.id,
        campaign_id=campaign.id if campaign else None,
        prospect_id=prospect.id,
        step_type=step_type,
        variant=variant,
        subject=gen.subject,
        opening=gen.opening,
        body=gen.body,
        value_proposition=gen.value_proposition,
        call_to_action=gen.call_to_action,
        personalization_evidence=ev_list,
        generator=generator,
        status="pending_approval",
        version=1,
        version_history=[{"version": 1, "subject": gen.subject, "body": gen.body, "at": utcnow().isoformat()}],
        is_demo=prospect.is_demo,
    )
    db.add(draft)
    db.flush()
    log_activity(
        db, org.id, "outbound.draft_generated",
        f"Generated {step_type} draft for {prospect.contact.full_name} via {generator} (awaiting approval)",
        entity_type="email_draft", entity_id=draft.id, actor_id=actor_id, is_demo=prospect.is_demo,
    )
    return draft


def update_draft(db: Session, org_id: uuid.UUID, draft_id: uuid.UUID, *, subject: str | None, body: str | None) -> EmailDraft:
    draft = db.execute(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.organization_id == org_id)).scalar_one_or_none()
    if not draft:
        raise NotFound("Email draft not found")
    if draft.status == "sent":
        raise Conflict("Sent drafts cannot be edited")
    if subject is not None:
        draft.subject = subject
    if body is not None:
        draft.body = body
    draft.version += 1
    # Editing resets approval so a human re-approves the exact edited text
    if draft.status == "approved":
        draft.status = "pending_approval"
    draft.version_history = list(draft.version_history or []) + [
        {"version": draft.version, "subject": draft.subject, "body": draft.body, "at": utcnow().isoformat()}
    ]
    return draft


def review_draft(db: Session, org_id: uuid.UUID, draft_id: uuid.UUID, *, decision: str, reviewer_id: uuid.UUID,
                 notes: str | None = None) -> EmailDraft:
    draft = db.execute(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.organization_id == org_id)).scalar_one_or_none()
    if not draft:
        raise NotFound("Email draft not found")
    if draft.status == "sent":
        raise Conflict("Draft was already sent")
    draft.status = "approved" if decision == "approved" else "rejected"
    db.add(EmailApproval(
        organization_id=org_id, draft_id=draft.id, decision=decision,
        draft_version=draft.version, reviewer_id=reviewer_id, notes=notes,
    ))
    prospect = db.get(Prospect, draft.prospect_id)
    if decision == "approved" and prospect and not prospect.outreach_approved_at:
        prospect.outreach_approved_at = utcnow()
    log_activity(
        db, org_id, f"outbound.{decision}",
        f"Draft v{draft.version} {decision} for {prospect.contact.full_name if prospect else draft.prospect_id}",
        entity_type="email_draft", entity_id=draft.id, actor_id=reviewer_id, is_demo=draft.is_demo,
    )
    return draft


def send_approved_draft(db: Session, org: Organization, draft_id: uuid.UUID, *, actor_id: uuid.UUID | None = None) -> EmailDraft:
    draft = db.execute(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.organization_id == org.id)).scalar_one_or_none()
    if not draft:
        raise NotFound("Email draft not found")
    if draft.status != "approved":
        raise ComplianceBlocked("Human approval is required before sending any outbound message")

    # Verify latest approval matches current version
    latest_approval = db.execute(
        select(EmailApproval).where(EmailApproval.draft_id == draft.id, EmailApproval.decision == "approved")
        .order_by(EmailApproval.decided_at.desc())
    ).scalars().first()
    if not latest_approval or latest_approval.draft_version != draft.version:
        raise ComplianceBlocked("Draft was edited after approval; re-approval is required")

    prospect = db.get(Prospect, draft.prospect_id)
    if not prospect:
        raise NotFound("Prospect not found")
    contact = prospect.contact
    if contact.unsubscribed:
        draft.status = "blocked"
        draft.send_error = "Contact has unsubscribed"
        raise ComplianceBlocked("Contact has unsubscribed")

    sup = _is_suppressed(db, org.id, contact.email)
    if sup:
        draft.status = "blocked"
        draft.send_error = sup
        raise ComplianceBlocked(sup)

    # Daily send limit check
    limit = int((org.settings or {}).get("daily_send_limit", settings.default_daily_send_limit))
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    sent_24h = db.execute(
        select(func.count(OutboundEvent.id)).where(
            OutboundEvent.organization_id == org.id,
            OutboundEvent.event_type == "sent",
            OutboundEvent.occurred_at >= since,
        )
    ).scalar() or 0
    if sent_24h >= limit:
        raise ComplianceBlocked(f"Daily outbound send limit ({limit}) reached")

    # Append compliance footer with unsubscribe token
    unsub_tok = unsubscribe_token(org.id, contact.email)
    unsub_url = f"{settings.public_base_url}{settings.api_prefix}/outbound/unsubscribe?org_id={org.id}&email={contact.email}&token={unsub_tok}"
    footer = f"\n\n---\n{settings.company_postal_address}\nUnsubscribe: {unsub_url}"
    full_body = draft.body + footer

    sl = get_smartlead()
    campaign = db.get(Campaign, draft.campaign_id) if draft.campaign_id else None
    ext_cid = campaign.external_campaign_id if campaign and campaign.external_campaign_id else sl.create_campaign(
        campaign.name if campaign else "Ad-hoc Outbound"
    )
    if campaign and not campaign.external_campaign_id:
        campaign.external_campaign_id = ext_cid

    try:
        msg_id = sl.add_lead(ext_cid, {
            "email": contact.email,
            "first_name": contact.first_name or contact.full_name,
            "last_name": contact.last_name or "",
            "company_name": prospect.company.name if prospect.company else "",
            "custom_fields": {"custom_subject": draft.subject or "", "custom_body": full_body},
        })
    except ProviderError as exc:
        draft.status = "failed"
        draft.send_error = exc.message
        raise

    draft.status = "sent"
    draft.provider_message_id = msg_id
    draft.sent_at = utcnow()
    if not prospect.contacted_at:
        prospect.contacted_at = draft.sent_at
    if prospect.status in ("new", "enriched", "qualified", "crm_synced"):
        prospect.status = "contacted"

    db.add(OutboundEvent(
        organization_id=org.id,
        campaign_id=draft.campaign_id,
        prospect_id=prospect.id,
        draft_id=draft.id,
        event_type="sent",
        provider=sl.provider_label,
        provider_event_id=msg_id,
        is_simulated=(sl.mode == "mock"),
        details={"subject": draft.subject, "simulated": sl.mode == "mock"},
    ))
    log_activity(
        db, org.id, "outbound.sent",
        f"Outbound {'simulated' if sl.mode == 'mock' else 'sent'} to {contact.email} via {sl.provider_label}",
        entity_type="email_draft", entity_id=draft.id, actor_id=actor_id, is_demo=draft.is_demo,
    )
    return draft
