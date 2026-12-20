from __future__ import annotations

import hmac
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import Ctx, get_ctx, writer, admin
from app.core.errors import Conflict
from app.core.security import unsubscribe_token
from app.integrations.smartlead.client import get_smartlead
from app.models import ICPProfile, Campaign, Contact, EmailDraft, OutboundEvent, Prospect, SuppressionEntry
from app.schemas import (
    CampaignCreate, DraftDecisionRequest, DraftUpdateRequest, OutboundGenerateRequest, SuppressionCreate,
)
from app.services import outbound as O

router = APIRouter(prefix="/outbound", tags=["outbound"])


def _ser_draft(d: EmailDraft, prospect: Prospect | None = None) -> dict:
    return {
        "id": str(d.id),
        "campaign_id": str(d.campaign_id) if d.campaign_id else None,
        "prospect_id": str(d.prospect_id),
        "prospect_name": prospect.contact.full_name if prospect and prospect.contact else None,
        "prospect_email": prospect.contact.email if prospect and prospect.contact else None,
        "company_name": prospect.company.name if prospect and prospect.company else None,
        "step_type": d.step_type,
        "variant": d.variant,
        "subject": d.subject,
        "opening": d.opening,
        "body": d.body,
        "value_proposition": d.value_proposition,
        "call_to_action": d.call_to_action,
        "personalization_evidence": d.personalization_evidence,
        "generator": d.generator,
        "status": d.status,
        "version": d.version,
        "version_history": d.version_history,
        "send_error": d.send_error,
        "provider_message_id": d.provider_message_id,
        "sent_at": d.sent_at,
        "is_demo": d.is_demo,
        "created_at": d.created_at,
    }


@router.get("/campaigns")
def list_campaigns(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(select(Campaign).where(Campaign.organization_id == ctx.org_id).order_by(Campaign.created_at.desc())).scalars().all()
    sl = get_smartlead()
    return {
        "smartlead_mode": sl.mode,
        "items": [
            {
                "id": str(c.id), "name": c.name, "description": c.description, "status": c.status,
                "channel": c.channel, "provider": c.provider, "external_campaign_id": c.external_campaign_id,
                "value_proposition": c.value_proposition, "daily_send_limit": c.daily_send_limit,
                "spend_usd": c.spend_usd, "is_demo": c.is_demo, "created_at": c.created_at,
            } for c in rows
        ],
    }


@router.post("/campaigns", status_code=201)
def create_campaign(body: CampaignCreate, ctx: Ctx = Depends(writer)):
    if body.icp_profile_id and not ctx.db.scalar(select(ICPProfile.id).where(
        ICPProfile.organization_id == ctx.org_id, ICPProfile.id == body.icp_profile_id
    )):
        raise Conflict("Unknown ICP profile")
    dup = ctx.db.execute(select(Campaign).where(Campaign.organization_id == ctx.org_id, Campaign.name == body.name)).scalar_one_or_none()
    if dup:
        raise Conflict(f"Campaign '{body.name}' already exists")
    sl = get_smartlead()
    c = Campaign(
        organization_id=ctx.org_id, name=body.name, description=body.description, status="active",
        channel=body.channel, icp_profile_id=body.icp_profile_id, value_proposition=body.value_proposition,
        messaging_guidelines=body.messaging_guidelines, provider=sl.provider_label,
        daily_send_limit=body.daily_send_limit, is_demo=ctx.org.is_demo,
    )
    ctx.db.add(c)
    ctx.db.commit()
    ctx.db.refresh(c)
    return {"id": str(c.id), "name": c.name, "status": c.status, "provider": c.provider}


@router.post("/generate", status_code=201)
def generate_outbound(body: OutboundGenerateRequest, ctx: Ctx = Depends(writer)):
    draft = O.generate_draft(
        ctx.db, ctx.org, body.prospect_id, campaign_id=body.campaign_id,
        step_type=body.step_type, variant=body.variant, actor_id=ctx.user.id,
    )
    ctx.db.commit()
    ctx.db.refresh(draft)
    return _ser_draft(draft, ctx.db.get(Prospect, draft.prospect_id))


@router.get("/drafts")
def list_drafts(status: str | None = None, campaign_id: uuid.UUID | None = None, ctx: Ctx = Depends(get_ctx)):
    q = select(EmailDraft).where(EmailDraft.organization_id == ctx.org_id)
    if status:
        q = q.where(EmailDraft.status == status)
    if campaign_id:
        q = q.where(EmailDraft.campaign_id == campaign_id)
    rows = ctx.db.execute(q.order_by(EmailDraft.created_at.desc()).limit(100)).scalars().all()
    return {"items": [_ser_draft(d, ctx.db.get(Prospect, d.prospect_id)) for d in rows]}


@router.put("/{draft_id}")
def edit_draft(draft_id: uuid.UUID, body: DraftUpdateRequest, ctx: Ctx = Depends(writer)):
    draft = O.update_draft(ctx.db, ctx.org_id, draft_id, subject=body.subject, body=body.body)
    ctx.db.commit()
    ctx.db.refresh(draft)
    return _ser_draft(draft, ctx.db.get(Prospect, draft.prospect_id))


@router.post("/{draft_id}/approve")
def approve_draft(draft_id: uuid.UUID, body: DraftDecisionRequest | None = None, ctx: Ctx = Depends(admin)):
    draft = O.review_draft(ctx.db, ctx.org_id, draft_id, decision="approved", reviewer_id=ctx.user.id, notes=body.notes if body else None)
    ctx.db.commit()
    ctx.db.refresh(draft)
    return _ser_draft(draft, ctx.db.get(Prospect, draft.prospect_id))


@router.post("/{draft_id}/reject")
def reject_draft(draft_id: uuid.UUID, body: DraftDecisionRequest | None = None, ctx: Ctx = Depends(admin)):
    draft = O.review_draft(ctx.db, ctx.org_id, draft_id, decision="rejected", reviewer_id=ctx.user.id, notes=body.notes if body else None)
    ctx.db.commit()
    ctx.db.refresh(draft)
    return _ser_draft(draft, ctx.db.get(Prospect, draft.prospect_id))


@router.post("/{draft_id}/send")
def send_draft(draft_id: uuid.UUID, ctx: Ctx = Depends(admin)):
    draft = O.send_approved_draft(ctx.db, ctx.org, draft_id, actor_id=ctx.user.id)
    ctx.db.commit()
    ctx.db.refresh(draft)
    return _ser_draft(draft, ctx.db.get(Prospect, draft.prospect_id))


@router.get("/suppression")
def list_suppression(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(select(SuppressionEntry).where(SuppressionEntry.organization_id == ctx.org_id)).scalars().all()
    return {"items": [{"id": str(r.id), "value": r.value, "kind": r.kind, "reason": r.reason, "created_at": r.created_at} for r in rows]}


@router.post("/suppression", status_code=201)
def add_suppression(body: SuppressionCreate, ctx: Ctx = Depends(writer)):
    val = body.value.strip().lower()
    if body.kind == "domain" and not val.startswith("@"):
        val = "@" + val
    existing = ctx.db.execute(select(SuppressionEntry).where(SuppressionEntry.organization_id == ctx.org_id, SuppressionEntry.value == val)).scalar_one_or_none()
    if existing:
        return {"id": str(existing.id), "value": existing.value, "kind": existing.kind, "reason": existing.reason}
    entry = SuppressionEntry(organization_id=ctx.org_id, value=val, kind=body.kind, reason=body.reason)
    ctx.db.add(entry)
    ctx.db.commit()
    return {"id": str(entry.id), "value": entry.value, "kind": entry.kind, "reason": entry.reason}


@router.get("/events")
def list_outbound_events(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(
        select(OutboundEvent).where(OutboundEvent.organization_id == ctx.org_id).order_by(OutboundEvent.occurred_at.desc()).limit(100)
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(e.id), "campaign_id": str(e.campaign_id) if e.campaign_id else None,
                "prospect_id": str(e.prospect_id) if e.prospect_id else None,
                "event_type": e.event_type, "provider": e.provider, "is_simulated": e.is_simulated,
                "occurred_at": e.occurred_at, "details": e.details,
            } for e in rows
        ]
    }


@router.get("/unsubscribe", response_class=PlainTextResponse)
def unsubscribe(org_id: uuid.UUID = Query(...), email: str = Query(...), token: str = Query(...), db: Session = Depends(get_db)):
    expected = unsubscribe_token(org_id, email)
    if not token.isascii() or not hmac.compare_digest(expected, token):
        return PlainTextResponse("Invalid unsubscribe link.", status_code=400)
    em = email.lower()
    for c in db.execute(select(Contact).where(Contact.organization_id == org_id, Contact.email == em)).scalars():
        c.unsubscribed = True
    if not db.execute(select(SuppressionEntry).where(SuppressionEntry.organization_id == org_id, SuppressionEntry.value == em)).scalar_one_or_none():
        db.add(SuppressionEntry(organization_id=org_id, value=em, kind="email", reason="unsubscribe"))
    db.commit()
    return "You have been unsubscribed and added to the suppression list."
