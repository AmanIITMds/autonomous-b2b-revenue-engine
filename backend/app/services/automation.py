"""Automation Center: internal workflow executor + n8n webhook integration + retries + idempotency."""
from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.errors import Conflict, NotFound
from app.integrations.base import ProviderError
from app.integrations.n8n.client import n8n_client
from app.models import AutomationExecution, AutomationWorkflow, Prospect
from app.models.mixins import utcnow
from app.services import crm as crm_svc
from app.services import enrichment as enrich_svc
from app.services import outbound as outbound_svc
from app.services import research as research_svc
from app.services import scoring as scoring_svc
from app.services.activity import log_activity

_executor = ThreadPoolExecutor(max_workers=settings.jobs_max_workers, thread_name_prefix="rev-worker")

WORKFLOW_CATALOG = [
    ("prospect_ingestion", "Prospect Ingestion", "Normalize, validate and deduplicate incoming prospect batches.", "webhook"),
    ("prospect_enrichment", "Prospect Enrichment Waterfall", "Run DB -> Apollo -> Clay -> Public Website enrichment.", "event"),
    ("ai_account_research", "AI Account Research", "Fetch permitted pages and extract evidence-backed buying signals.", "event"),
    ("lead_scoring", "Hybrid Lead Scoring", "Compute explainable 0-100 lead scores and optional ML propensity.", "event"),
    ("crm_synchronization", "HubSpot CRM Synchronization", "Upsert qualified contacts, companies, associations and deals.", "event"),
    ("outbound_draft_generation", "Personalized Outbound Drafts", "Generate evidence-backed drafts into the human approval queue.", "manual"),
    ("approved_campaign_execution", "Approved Outbound Execution", "Send human-approved drafts via Smartlead with compliance checks.", "manual"),
    ("reply_tracking", "Reply & Engagement Tracking", "Process outbound reply/meeting webhooks and update funnel milestones.", "webhook"),
    ("analytics_refresh", "Revenue Analytics Refresh", "Recompute funnel, attribution, and active experiment statistics.", "schedule"),
]


def ensure_default_workflows(db: Session, org_id: uuid.UUID) -> list[AutomationWorkflow]:
    existing = {w.key: w for w in db.execute(select(AutomationWorkflow).where(AutomationWorkflow.organization_id == org_id)).scalars()}
    created = []
    for key, name, desc, trig in WORKFLOW_CATALOG:
        executor = "n8n" if key == "prospect_enrichment" and n8n_client.configured else "internal"
        if key in existing and existing[key].executor != executor:
            existing[key].executor = executor
        if key not in existing:
            wf = AutomationWorkflow(
                organization_id=org_id, key=key, name=name, description=desc,
                trigger_type=trig, executor=executor,
                n8n_webhook_path=f"revenue-engine/{key.replace('_', '-')}",
            )
            db.add(wf)
            created.append(wf)
    db.flush()
    return list(db.execute(select(AutomationWorkflow).where(AutomationWorkflow.organization_id == org_id).order_by(AutomationWorkflow.name)).scalars())


def _run_internal_step(db: Session, org_id: uuid.UUID, workflow_key: str, payload: dict, actor_id: uuid.UUID | None,
                       execution_id: uuid.UUID) -> dict:
    if workflow_key == "prospect_enrichment":
        pid = uuid.UUID(payload["prospect_id"]) if payload.get("prospect_id") else None
        cid = uuid.UUID(payload["company_id"]) if payload.get("company_id") else None
        if not pid and not cid:
            # batch enrich first 5 pending prospects
            pending = list(db.execute(select(Prospect).where(Prospect.organization_id == org_id, Prospect.enrichment_status == "pending").limit(5)).scalars())
            ids = [str(enrich_svc.run_enrichment(db, org_id, prospect_id=p.id, actor_id=actor_id, execution_id=execution_id).id) for p in pending]
            return {"enriched_count": len(ids), "record_ids": ids}
        rec = enrich_svc.run_enrichment(db, org_id, prospect_id=pid, company_id=cid, actor_id=actor_id, execution_id=execution_id)
        return {"enrichment_id": str(rec.id), "status": rec.status, "confidence": rec.confidence}

    if workflow_key == "ai_account_research":
        cid = uuid.UUID(payload["company_id"])
        res = research_svc.run_account_research(db, org_id, cid, actor_id=actor_id)
        return {"research_id": str(res.id), "provider": res.provider, "summary": res.summary}

    if workflow_key == "lead_scoring":
        pid = uuid.UUID(payload["prospect_id"]) if payload.get("prospect_id") else None
        if pid:
            ls = scoring_svc.calculate_score(db, org_id, pid, actor_id=actor_id)
            return {"prospect_id": str(pid), "total": ls.total, "priority": ls.priority}
        prospects = list(db.execute(select(Prospect).where(Prospect.organization_id == org_id).limit(25)).scalars())
        for p in prospects:
            scoring_svc.calculate_score(db, org_id, p.id, actor_id=actor_id)
        return {"scored_count": len(prospects)}

    if workflow_key == "crm_synchronization":
        pid = uuid.UUID(payload["prospect_id"])
        recs = crm_svc.sync_prospect_to_crm(db, org_id, pid, create_deal=bool(payload.get("create_deal")), triggered_by="workflow", actor_id=actor_id)
        return {"sync_records": len(recs), "all_ok": all(r.status == "success" for r in recs)}

    if workflow_key == "outbound_draft_generation":
        from app.models import Organization
        org = db.get(Organization, org_id)
        pid = uuid.UUID(payload["prospect_id"])
        draft = outbound_svc.generate_draft(db, org, pid, actor_id=actor_id)
        return {"draft_id": str(draft.id), "status": draft.status}

    if workflow_key == "analytics_refresh":
        from app.services.analytics import overview_metrics
        return overview_metrics(db, org_id)
    raise Conflict("Use the dedicated import, approval or webhook endpoint")


def _execute_in_session(execution_id: uuid.UUID) -> None:
    db = SessionLocal()
    try:
        ex = db.scalar(select(AutomationExecution).where(AutomationExecution.id == execution_id).with_for_update())
        if not ex or ex.status != "queued":
            return
        ex.status = "running"
        ex.started_at = utcnow()
        db.commit()

        try:
            if ex.executor == "n8n" and n8n_client.configured:
                wf = db.get(AutomationWorkflow, ex.workflow_id) if ex.workflow_id else None
                path = (wf.n8n_webhook_path if wf and wf.n8n_webhook_path else ex.workflow_key)
                out = n8n_client.trigger(path, {"execution_id": str(ex.id), "workflow_key": ex.workflow_key, "input": ex.input})
                if not isinstance(out, dict) or (not out.get("async") and out.get("status") not in ("partial", "enriched", "succeeded")):
                    raise RuntimeError("No confirmed workflow result")
                ex.output = out
                ex.status = "awaiting_event" if out.get("async") else "succeeded"
            else:
                if (ex.input or {}).get("simulate_failure"):
                    raise RuntimeError("Simulated workflow failure requested for retry demonstration")
                out = _run_internal_step(db, ex.organization_id, ex.workflow_key, ex.input or {}, ex.triggered_by, ex.id)
                ex.output = out
                ex.status = "succeeded"
            ex.finished_at = utcnow()
            if ex.started_at and ex.finished_at:
                s = ex.started_at if ex.started_at.tzinfo else ex.started_at.replace(tzinfo=None)
                f = ex.finished_at if ex.finished_at.tzinfo else ex.finished_at.replace(tzinfo=None)
                ex.duration_ms = max(1, int((f.replace(tzinfo=None) - s.replace(tzinfo=None)).total_seconds() * 1000))
        except Exception as exc:
            db.rollback()
            ex.status = "failed"
            ex.error = type(exc).__name__
            ex.finished_at = utcnow()
        db.commit()
    finally:
        db.close()


def trigger_workflow(
    db: Session,
    org_id: uuid.UUID,
    workflow_key: str,
    *,
    payload: dict | None = None,
    idempotency_key: str | None = None,
    trigger_source: str = "manual",
    actor_id: uuid.UUID | None = None,
    parent_execution_id: uuid.UUID | None = None,
    attempt: int = 1,
) -> AutomationExecution:
    from app.models import Organization
    db.scalar(select(Organization.id).where(Organization.id == org_id).with_for_update())
    ensure_default_workflows(db, org_id)
    wf = db.execute(
        select(AutomationWorkflow).where(AutomationWorkflow.organization_id == org_id, AutomationWorkflow.key == workflow_key)
    ).scalar_one_or_none()
    if not wf:
        raise NotFound(f"Unknown workflow '{workflow_key}'")

    if not wf.is_enabled or workflow_key == "approved_campaign_execution":
        raise Conflict("Use the approved draft action for sending. Disabled workflows cannot run.")
    if wf.executor == "n8n" and not (payload or {}).get("prospect_id"):
        raise Conflict("Select one prospect for the n8n enrichment workflow")
    if wf.executor == "internal" and workflow_key in ("reply_tracking", "prospect_ingestion"):
        raise Conflict("Use CSV import or signed event callbacks")
    if idempotency_key:
        dup = db.execute(
            select(AutomationExecution).where(AutomationExecution.organization_id == org_id, AutomationExecution.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if dup:
            if dup.workflow_key != workflow_key or dup.input != (payload or {}):
                raise Conflict("Idempotency key already used for different input")
            return dup

    executor = "n8n" if (wf.executor == "n8n" and n8n_client.configured) else "internal"
    ex = AutomationExecution(
        organization_id=org_id,
        workflow_id=wf.id,
        workflow_key=wf.key,
        status="queued",
        executor=executor,
        trigger_source=trigger_source,
        idempotency_key=idempotency_key,
        input=payload or {},
        attempt=attempt,
        parent_execution_id=parent_execution_id,
        triggered_by=actor_id,
    )
    db.add(ex)
    db.flush()
    log_activity(db, org_id, "automation.triggered", f"Triggered workflow '{wf.name}' ({executor})",
                 entity_type="automation_execution", entity_id=ex.id, actor_id=actor_id)
    db.commit()

    if settings.jobs_eager or settings.environment in ("test", "production"):
        _execute_in_session(ex.id)
        db.refresh(ex)
    else:
        _executor.submit(_execute_in_session, ex.id)
    return ex


def retry_execution(db: Session, org_id: uuid.UUID, execution_id: uuid.UUID, *, actor_id: uuid.UUID | None = None) -> AutomationExecution:
    ex = db.execute(
        select(AutomationExecution).where(AutomationExecution.id == execution_id, AutomationExecution.organization_id == org_id)
    ).scalar_one_or_none()
    if not ex:
        raise NotFound("Execution not found")
    if ex.status not in ("failed",):
        raise Conflict("Only failed executions can be retried")
    wf = db.get(AutomationWorkflow, ex.workflow_id) if ex.workflow_id else None
    if wf and ex.attempt > wf.max_retries:
        raise Conflict("Retry limit reached")
    clean_input = {k: v for k, v in (ex.input or {}).items() if k != "simulate_failure"}
    return trigger_workflow(
        db, org_id, ex.workflow_key, payload=clean_input, trigger_source="retry",
        actor_id=actor_id, parent_execution_id=ex.id, attempt=ex.attempt + 1, idempotency_key=f"retry:{ex.id}",
    )
