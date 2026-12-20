from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import Ctx, get_ctx, writer
from app.core.security import verify_signature
from app.integrations.n8n.client import SIGNATURE_HEADER, n8n_client
from app.models import EmailDraft, Organization, AutomationExecution, Company, Contact, OutboundEvent, Prospect, SuppressionEntry
from app.models.mixins import utcnow
from app.schemas import WorkflowTriggerRequest
from app.services import automation as Auto

router = APIRouter(tags=["automation"])


def _ser_exec(ex: AutomationExecution) -> dict:
    return {
        "id": str(ex.id),
        "workflow_key": ex.workflow_key,
        "status": ex.status,
        "executor": ex.executor,
        "trigger_source": ex.trigger_source,
        "idempotency_key": ex.idempotency_key,
        "input": ex.input,
        "output": ex.output,
        "error": ex.error,
        "attempt": ex.attempt,
        "parent_execution_id": str(ex.parent_execution_id) if ex.parent_execution_id else None,
        "is_demo": ex.is_demo,
        "created_at": ex.created_at,
        "started_at": ex.started_at,
        "finished_at": ex.finished_at,
        "duration_ms": ex.duration_ms,
    }


@router.get("/automation/workflows")
def list_workflows(ctx: Ctx = Depends(get_ctx)):
    wfs = Auto.ensure_default_workflows(ctx.db, ctx.org_id)
    ctx.db.commit()
    return {
        "n8n_configured": n8n_client.configured,
        "items": [
            {
                "id": str(w.id), "key": w.key, "name": w.name, "description": w.description,
                "trigger_type": w.trigger_type, "executor": w.executor,
                "n8n_webhook_path": w.n8n_webhook_path, "is_enabled": w.is_enabled, "max_retries": w.max_retries,
            } for w in wfs
        ],
    }


@router.post("/automation/trigger", status_code=201)
def trigger_workflow(body: WorkflowTriggerRequest, ctx: Ctx = Depends(writer)):
    ex = Auto.trigger_workflow(
        ctx.db, ctx.org_id, body.workflow_key, payload=body.payload,
        idempotency_key=body.idempotency_key, trigger_source="manual", actor_id=ctx.user.id,
    )
    return _ser_exec(ex)


@router.get("/automation/executions")
def list_executions(status: str | None = None, ctx: Ctx = Depends(get_ctx)):
    q = select(AutomationExecution).where(AutomationExecution.organization_id == ctx.org_id)
    if status:
        q = q.where(AutomationExecution.status == status)
    rows = ctx.db.execute(q.order_by(AutomationExecution.created_at.desc()).limit(100)).scalars().all()
    return {"items": [_ser_exec(r) for r in rows]}


@router.post("/automation/{execution_id}/retry", status_code=201)
def retry_workflow_execution(execution_id: uuid.UUID, ctx: Ctx = Depends(writer)):
    ex = Auto.retry_execution(ctx.db, ctx.org_id, execution_id, actor_id=ctx.user.id)
    return _ser_exec(ex)


@router.post("/automation/callback")
async def n8n_callback(
    request: Request,
    x_revenue_engine_signature: str | None = Header(default=None, alias=SIGNATURE_HEADER),
    db: Session = Depends(get_db),
):
    raw = await request.body()
    if not verify_signature(raw, x_revenue_engine_signature, settings.n8n_webhook_secret):
        raise HTTPException(401, "Invalid webhook signature")
    data = await callback_data(request)
    ex_id = identifier(data, "execution_id")
    ex = db.get(AutomationExecution, ex_id, with_for_update=True)
    if not ex:
        raise HTTPException(404, "Execution not found")
    if ex.executor != "n8n" or ex.status != "awaiting_event":
        raise HTTPException(409, "Execution is not awaiting a callback")
    if data.get("status") not in ("succeeded", "failed"):
        raise HTTPException(422, "Invalid callback status")
    ex.status = data["status"]
    ex.output = data.get("output", {})
    ex.error = str(data.get("error") or "")[:500] or None
    ex.finished_at = utcnow()
    db.commit()
    return {"ok": True}


@router.post("/webhooks/clay")
async def clay_callback(
    request: Request,
    x_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    raw = await request.body()
    if not verify_signature(raw, x_signature, settings.clay_callback_secret):
        raise HTTPException(401, "Invalid Clay callback signature")
    data = await callback_data(request)
    cid = identifier(data, "company_id")
    if cid:
        comp = db.get(Company, cid, with_for_update=True)
        if comp:
            for k in ("estimated_revenue", "employee_count", "industry", "technologies", "funding_stage"):
                if data.get(k) is not None and not getattr(comp, k):
                    setattr(comp, k, data[k])
            comp.enrichment_status = "enriched"
            db.commit()
    return {"ok": True}


async def callback_data(request: Request) -> dict:
    try:
        data = await request.json()
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    raise HTTPException(422, "Expected a JSON object")


def identifier(data: dict, key: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(data.get(key)))
    except ValueError:
        raise HTTPException(422, f"Invalid {key}") from None


@router.post("/webhooks/smartlead")
async def smartlead_webhook(request: Request, x_signature: str | None = Header(default=None),
                            db: Session = Depends(get_db)):
    if not verify_signature(await request.body(), x_signature, settings.smartlead_webhook_secret):
        raise HTTPException(401, "Invalid callback signature")
    data = await callback_data(request)
    org_id = identifier(data, "organization_id")
    draft_id = identifier(data, "draft_id")
    event_id = data.get("event_id")
    kinds = {"email_sent": "sent", "email_reply": "replied", "lead_unsubscribed": "unsubscribed",
             "email_open": "opened", "email_bounced": "bounced"}
    kind = kinds.get(str(data.get("event_type")))
    if not kind or not isinstance(event_id, str) or not 1 <= len(event_id) <= 120:
        raise HTTPException(422, "Expected a supported event and event_id")
    db.scalar(select(Organization.id).where(Organization.id == org_id).with_for_update())
    key = f"smartlead-{event_id}"
    if db.scalar(select(OutboundEvent.id).where(OutboundEvent.organization_id == org_id,
                                                 OutboundEvent.provider_event_id == key)):
        return {"ok": True, "duplicate": True}
    draft = db.scalar(select(EmailDraft).where(EmailDraft.organization_id == org_id,
                                               EmailDraft.id == draft_id).with_for_update())
    if not draft or draft.is_demo:
        raise HTTPException(404, "Unknown draft")
    if draft.status not in ("queued", "sent", "uncertain"):
        raise HTTPException(409, "Draft is not ready for events")
    prospect = db.scalar(select(Prospect).where(Prospect.id == draft.prospect_id,
                                               Prospect.organization_id == org_id))
    email = str(data.get("to_email", "")).lower().strip()
    if not prospect or not email or prospect.contact.organization_id != org_id or prospect.contact.email != email:
        raise HTTPException(422, "Recipient mismatch")
    if kind == "sent":
        if draft.status == "sent":
            return {"ok": True, "duplicate": True}
        reservation = db.scalar(select(OutboundEvent).where(OutboundEvent.organization_id == org_id,
            OutboundEvent.draft_id == draft.id, OutboundEvent.event_type == "reserved"))
        if not reservation:
            raise HTTPException(409, "Missing reservation")
        reservation.event_type = "confirmed"
        draft.status, draft.sent_at = "sent", utcnow()
        prospect.contacted_at = prospect.contacted_at or draft.sent_at
        if prospect.status in ("new", "enriched", "qualified", "crm_synced"):
            prospect.status = "contacted"
    elif kind == "unsubscribed":
        prospect.contact.unsubscribed = True
        if not db.scalar(select(SuppressionEntry.id).where(SuppressionEntry.organization_id == org_id,
                                                          SuppressionEntry.value == email)):
            db.add(SuppressionEntry(organization_id=org_id, value=email, kind="email", reason="unsubscribe"))
    elif kind == "replied" and not prospect.replied_at:
        prospect.replied_at = utcnow()
    db.add(OutboundEvent(organization_id=org_id, campaign_id=draft.campaign_id, draft_id=draft.id,
                         prospect_id=prospect.id, event_type=kind, provider="smartlead",
                         provider_event_id=key, is_simulated=False))
    db.commit()
    return {"ok": True}
