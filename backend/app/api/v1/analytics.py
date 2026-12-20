from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select

from app.core.deps import Ctx, get_ctx, writer
from app.core.errors import AppError, NotFound
from app.models import Campaign, Prospect, ActivityLog, Experiment, ExperimentAssignment, ExperimentResult, OutboundEvent
from app.schemas import ExperimentCreate, ExperimentEventSimRequest
from app.services import analytics as A

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def get_overview(days: int | None = Query(None, ge=1, le=365), ctx: Ctx = Depends(get_ctx)):
    data = A.overview_metrics(ctx.db, ctx.org_id, days=days)
    recent = ctx.db.execute(
        select(ActivityLog).where(ActivityLog.organization_id == ctx.org_id).order_by(ActivityLog.created_at.desc()).limit(15)
    ).scalars().all()
    data["recent_activity"] = [
        {"id": str(a.id), "action": a.action, "message": a.message, "is_demo": a.is_demo, "created_at": a.created_at}
        for a in recent
    ]
    return data


@router.get("/funnel")
def get_funnel(ctx: Ctx = Depends(get_ctx)):
    return {"stages": A.funnel_metrics(ctx.db, ctx.org_id)}


@router.get("/campaigns")
def get_campaigns(ctx: Ctx = Depends(get_ctx)):
    return {"items": A.campaign_analytics(ctx.db, ctx.org_id)}


@router.get("/revenue")
def get_revenue(ctx: Ctx = Depends(get_ctx)):
    return A.revenue_analytics(ctx.db, ctx.org_id)


@router.get("/experiments")
def list_experiments(ctx: Ctx = Depends(get_ctx)):
    exps = ctx.db.execute(select(Experiment).where(Experiment.organization_id == ctx.org_id).order_by(Experiment.created_at.desc())).scalars().all()
    items = []
    for e in exps:
        latest = ctx.db.execute(
            select(ExperimentResult).where(ExperimentResult.experiment_id == e.id).order_by(ExperimentResult.computed_at.desc())
        ).scalars().first()
        items.append({
            "id": str(e.id), "name": e.name, "hypothesis": e.hypothesis,
            "control_label": e.control_label, "treatment_label": e.treatment_label,
            "success_metric": e.success_metric, "status": e.status, "confidence_level": e.confidence_level,
            "is_demo": e.is_demo, "created_at": e.created_at,
            "latest_result": {
                "control_n": latest.control_n, "control_conversions": latest.control_conversions, "control_rate": latest.control_rate,
                "treatment_n": latest.treatment_n, "treatment_conversions": latest.treatment_conversions, "treatment_rate": latest.treatment_rate,
                "absolute_lift": latest.absolute_lift, "relative_lift": latest.relative_lift,
                "ci_low": latest.ci_low, "ci_high": latest.ci_high, "p_value": latest.p_value,
                "test_used": latest.test_used, "assumptions_met": latest.assumptions_met,
                "is_significant": latest.is_significant, "notes": latest.notes,
            } if latest else None,
        })
    return {"items": items}


@router.post("/experiments", status_code=201)
def create_experiment(body: ExperimentCreate, ctx: Ctx = Depends(writer)):
    if body.campaign_id and not ctx.db.scalar(select(Campaign.id).where(
        Campaign.id == body.campaign_id, Campaign.organization_id == ctx.org_id)):
        raise NotFound("Campaign not found")
    ids = body.assign_prospect_ids
    if ids and len(ctx.db.scalars(select(Prospect.id).where(
        Prospect.id.in_(ids), Prospect.organization_id == ctx.org_id)).all()) != len(ids):
        raise AppError("Check prospect ownership and duplicate assignments")
    exp = Experiment(
        organization_id=ctx.org_id, name=body.name, hypothesis=body.hypothesis, campaign_id=body.campaign_id,
        control_label=body.control_label, treatment_label=body.treatment_label,
        control_description=body.control_description, treatment_description=body.treatment_description,
        success_metric=body.success_metric, confidence_level=body.confidence_level, is_demo=ctx.org.is_demo,
    )
    ctx.db.add(exp)
    ctx.db.flush()
    for idx, pid in enumerate(body.assign_prospect_ids):
        ctx.db.add(ExperimentAssignment(experiment_id=exp.id, prospect_id=pid, variant="treatment" if idx % 2 == 0 else "control"))
    ctx.db.flush()
    res = A.compute_experiment_stats(ctx.db, ctx.org_id, exp.id)
    ctx.db.commit()
    return {"id": str(exp.id), "name": exp.name, "control_n": res.control_n, "treatment_n": res.treatment_n}


@router.post("/experiments/{experiment_id}/compute")
def recompute_experiment(experiment_id: uuid.UUID, ctx: Ctx = Depends(writer)):
    res = A.compute_experiment_stats(ctx.db, ctx.org_id, experiment_id)
    ctx.db.commit()
    return {
        "control_n": res.control_n, "control_conversions": res.control_conversions, "control_rate": res.control_rate,
        "treatment_n": res.treatment_n, "treatment_conversions": res.treatment_conversions, "treatment_rate": res.treatment_rate,
        "absolute_lift": res.absolute_lift, "p_value": res.p_value, "is_significant": res.is_significant, "notes": res.notes,
    }


@router.post("/experiments/{experiment_id}/record-event")
def record_experiment_event(experiment_id: uuid.UUID, body: ExperimentEventSimRequest, ctx: Ctx = Depends(writer)):
    if not ctx.org.is_demo:
        raise AppError("Synthetic events are limited to the demo", status_code=403)
    if not ctx.db.scalar(select(Prospect.id).join(ExperimentAssignment, ExperimentAssignment.prospect_id == Prospect.id)
                         .join(Experiment, ExperimentAssignment.experiment_id == Experiment.id)
                         .where(Experiment.id == experiment_id, Experiment.organization_id == ctx.org_id,
                                Prospect.id == body.prospect_id, Prospect.organization_id == ctx.org_id)):
        raise NotFound("Assignment not found")
    ctx.db.add(OutboundEvent(
        organization_id=ctx.org_id, prospect_id=body.prospect_id, event_type=body.event_type,
        provider="experiment_recorded", is_simulated=ctx.org.is_demo,
    ))
    ctx.db.flush()
    res = A.compute_experiment_stats(ctx.db, ctx.org_id, experiment_id)
    ctx.db.commit()
    return {"recorded": True, "control_rate": res.control_rate, "treatment_rate": res.treatment_rate, "p_value": res.p_value}


@router.get("/export/csv")
def export_csv(ctx: Ctx = Depends(get_ctx)):
    csv_text = A.export_prospects_csv(ctx.db, ctx.org_id)
    return Response(content=csv_text, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=prospects_export.csv"})


@router.get("/export/powerbi")
def export_powerbi(ctx: Ctx = Depends(get_ctx)):
    xlsx = A.export_powerbi_xlsx(ctx.db, ctx.org_id)
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=revenue_engine_powerbi.xlsx"},
    )
