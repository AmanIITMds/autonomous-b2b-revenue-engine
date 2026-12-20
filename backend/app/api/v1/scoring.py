from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import Ctx, get_ctx, writer
from app.core.errors import AppError
from app.models import LeadScore, Prospect, ScoringModel
from app.schemas import ScoreCalculateRequest
from app.services import scoring as S

router = APIRouter(prefix="/scoring", tags=["scoring"])


def _ser_score(ls: LeadScore, prospect: Prospect | None = None) -> dict:
    return {
        "id": str(ls.id),
        "prospect_id": str(ls.prospect_id),
        "prospect_name": prospect.contact.full_name if prospect and prospect.contact else None,
        "company_name": prospect.company.name if prospect and prospect.company else None,
        "icp_fit": ls.icp_fit,
        "buying_intent": ls.buying_intent,
        "company_growth": ls.company_growth,
        "technology": ls.technology,
        "engagement": ls.engagement,
        "total": ls.total,
        "priority": ls.priority,
        "weights": ls.weights,
        "breakdown": ls.breakdown,
        "ml_probability": ls.ml_probability,
        "calculated_at": ls.calculated_at,
    }


def _ser_model(m: ScoringModel) -> dict:
    return {
        "id": str(m.id),
        "name": m.name,
        "version": m.version,
        "model_type": m.model_type,
        "status": m.status,
        "is_active": m.is_active,
        "training_data_source": m.training_data_source,
        "n_train": m.n_train,
        "n_test": m.n_test,
        "feature_names": m.feature_names,
        "metrics": m.metrics,
        "baseline_metrics": m.baseline_metrics,
        "calibration": m.calibration,
        "is_calibrated": m.is_calibrated,
        "notes": m.notes,
        "created_at": m.created_at,
    }


@router.post("/calculate")
def calculate_scores(body: ScoreCalculateRequest, ctx: Ctx = Depends(writer)):
    ids: list[uuid.UUID] = []
    if body.prospect_id:
        ids = [body.prospect_id]
    elif body.prospect_ids:
        ids = body.prospect_ids[:100]
    else:
        ids = list(ctx.db.execute(select(Prospect.id).where(Prospect.organization_id == ctx.org_id).limit(100)).scalars())

    results = []
    for pid in ids:
        ls = S.calculate_score(ctx.db, ctx.org_id, pid, icp_id=body.icp_id, actor_id=ctx.user.id)
        results.append(_ser_score(ls, ctx.db.get(Prospect, pid)))
    ctx.db.commit()
    return {"calculated": len(results), "items": results}


@router.get("/results")
def list_scoring_results(
    priority: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    ctx: Ctx = Depends(get_ctx),
):
    q = select(Prospect).where(Prospect.organization_id == ctx.org_id, Prospect.overall_score.is_not(None))
    if priority:
        q = q.where(Prospect.priority == priority)
    prospects = ctx.db.execute(q.order_by(Prospect.overall_score.desc()).limit(limit)).scalars().all()
    items = []
    for p in prospects:
        latest = ctx.db.execute(
            select(LeadScore).where(LeadScore.prospect_id == p.id, LeadScore.organization_id == ctx.org_id)
            .order_by(LeadScore.calculated_at.desc())
        ).scalars().first()
        if latest:
            items.append(_ser_score(latest, p))
    # Distribution buckets
    dist = {"high": 0, "medium": 0, "low": 0, "disqualified": 0}
    for p in ctx.db.execute(select(Prospect).where(Prospect.organization_id == ctx.org_id, Prospect.priority.is_not(None))).scalars():
        if p.priority in dist:
            dist[p.priority] += 1
    return {"items": items, "distribution": dist}


@router.get("/models")
def list_models(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(
        select(ScoringModel).where(ScoringModel.organization_id == ctx.org_id).order_by(ScoringModel.created_at.desc())
    ).scalars().all()
    return {"items": [_ser_model(m) for m in rows]}


@router.post("/train", status_code=201)
def train_model(use_simulated_if_sparse: bool = True, ctx: Ctx = Depends(writer)):
    try:
        m = S.train_conversion_model(ctx.db, ctx.org_id, use_simulated_if_sparse=use_simulated_if_sparse and ctx.org.is_demo)
    except ValueError as exc:
        raise AppError(str(exc), code="insufficient_training_data", status_code=422) from exc
    ctx.db.commit()
    ctx.db.refresh(m)
    return _ser_model(m)


@router.get("/{prospect_id}")
def get_prospect_score_history(prospect_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    p = ctx.db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == ctx.org_id)).scalar_one_or_none()
    if not p:
        raise AppError("Prospect not found", status_code=404)
    rows = ctx.db.execute(
        select(LeadScore).where(LeadScore.prospect_id == prospect_id, LeadScore.organization_id == ctx.org_id)
        .order_by(LeadScore.calculated_at.desc())
    ).scalars().all()
    return {"items": [_ser_score(r, p) for r in rows]}
