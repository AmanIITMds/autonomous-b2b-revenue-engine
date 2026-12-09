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
from app.models import AutomationExecution, Company, Contact, OutboundEvent, Prospect, SuppressionEntry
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
    if settings.n8n_webhook_secret and not verify_signature(raw, x_revenue_engine_signature, settings.n8n_webhook_secret):
        raise HTTPException(401, "Invalid webhook signature")
    data = await request.json()
    ex_id = uuid.UUID(data["execution_id"])
    ex = db.get(AutomationExecution, ex_id)
    if not ex:
        raise HTTPException(404, "Execution not found")
    ex.status = "succeeded" if data.get("status", "succeeded") == "succeeded" else "failed"
    ex.output = data.get("output", {})
    ex.error = data.get("error")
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
    if settings.clay_callback_secret and not verify_signature(raw, x_signature, settings.clay_callback_secret):
        raise HTTPException(401, "Invalid Clay callback signature")
    data = await request.json()
    cid = data.get("company_id")
    if cid:
        comp = db.get(Company, uuid.UUID(cid))
        if comp:
            for k in ("estimated_revenue", "employee_count", "industry", "technologies", "funding_stage"):
                if data.get(k) is not None and not getattr(comp, k):
                    setattr(comp, k, data[k])
            comp.enrichment_status = "enriched"
            db.commit()
    return {"ok": True}


@router.post("/webhooks/smartlead")
async def smartlead_webhook(request: Request, db: Session = Depends(get_db)):
    data = await request.json()
    email = (data.get("to_email") or data.get("email") or "").lower()
    ev_type = (data.get("event_type") or "").lower()
    mapped = {"email_reply": "replied", "lead_unsubscribed": "unsubscribed", "email_open": "opened"}.get(ev_type, ev_type)
    if email:
        contact = db.execute(select(Contact).where(Contact.email == email)).scalars().first()
        if contact:
            prospect = db.execute(select(Prospect).where(Prospect.contact_id == contact.id)).scalars().first()
            if mapped == "unsubscribed":
                contact.unsubscribed = True
                if not db.execute(select(SuppressionEntry).where(SuppressionEntry.organization_id == contact.organization_id,
                                                                 SuppressionEntry.value == email)).scalar_one_or_none():
                    db.add(SuppressionEntry(organization_id=contact.organization_id, value=email, kind="email", reason="unsubscribe"))
            if prospect and mapped:
                db.add(OutboundEvent(
                    organization_id=contact.organization_id, prospect_id=prospect.id, event_type=mapped,
                    provider="smartlead", provider_event_id=data.get("event_id"), is_simulated=False, details=data,
                ))
                if mapped == "replied" and not prospect.replied_at:
                    prospect.replied_at = utcnow()
            db.commit()
    return {"ok": True}
