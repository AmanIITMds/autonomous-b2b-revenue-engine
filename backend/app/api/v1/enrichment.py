from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.deps import Ctx, get_ctx, writer
from app.core.errors import NotFound
from app.models import EnrichmentRecord
from app.schemas import EnrichmentRunRequest
from app.services import enrichment as enrich_svc

router = APIRouter(prefix="/enrichment", tags=["enrichment"])


def _ser(r: EnrichmentRecord) -> dict:
    return {
        "id": str(r.id),
        "prospect_id": str(r.prospect_id) if r.prospect_id else None,
        "company_id": str(r.company_id) if r.company_id else None,
        "status": r.status,
        "steps": r.steps,
        "field_results": r.field_results,
        "missing_fields": r.missing_fields,
        "confidence": r.confidence,
        "total_cost_usd": r.total_cost_usd,
        "cost_is_estimated": r.cost_is_estimated,
        "is_simulated": r.is_simulated,
        "error": r.error,
        "started_at": r.started_at,
        "completed_at": r.completed_at,
    }


@router.post("/run", status_code=201)
def run_enrichment(body: EnrichmentRunRequest, ctx: Ctx = Depends(writer)):
    rec = enrich_svc.run_enrichment(
        ctx.db, ctx.org_id, prospect_id=body.prospect_id, company_id=body.company_id,
        actor_id=ctx.user.id, force_refresh=body.force_refresh,
    )
    ctx.db.commit()
    ctx.db.refresh(rec)
    return _ser(rec)


@router.get("/history")
def list_enrichment_history(prospect_id: uuid.UUID | None = None, company_id: uuid.UUID | None = None, ctx: Ctx = Depends(get_ctx)):
    q = select(EnrichmentRecord).where(EnrichmentRecord.organization_id == ctx.org_id)
    if prospect_id:
        q = q.where(EnrichmentRecord.prospect_id == prospect_id)
    if company_id:
        q = q.where(EnrichmentRecord.company_id == company_id)
    rows = ctx.db.execute(q.order_by(EnrichmentRecord.started_at.desc()).limit(100)).scalars().all()
    return {"items": [_ser(r) for r in rows]}


@router.get("/{enrichment_id}")
def get_enrichment(enrichment_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    rec = ctx.db.execute(
        select(EnrichmentRecord).where(EnrichmentRecord.id == enrichment_id, EnrichmentRecord.organization_id == ctx.org_id)
    ).scalar_one_or_none()
    if not rec:
        raise NotFound("Enrichment record not found")
    return _ser(rec)
