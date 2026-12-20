"""PostgreSQL/SQL-backed Revenue Intelligence, Funnel Analytics, Attribution, A/B Stats & Exports."""
from __future__ import annotations

import csv
import io
import math
import uuid
from datetime import datetime, timedelta, timezone

import openpyxl
from scipy.stats import norm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import (
    AutomationExecution, BuyingSignal, CRMSyncRecord, Campaign, EmailDraft, EnrichmentRecord,
    Experiment, ExperimentAssignment, ExperimentResult, Opportunity, OutboundEvent, Prospect,
)
from app.services.normalize import csv_safe


def _parse_range(days: int | None) -> datetime | None:
    if not days:
        return None
    return datetime.now(timezone.utc) - timedelta(days=days)


def overview_metrics(db: Session, org_id: uuid.UUID, *, days: int | None = None) -> dict:
    since = _parse_range(days)
    p_q = select(Prospect).where(Prospect.organization_id == org_id)
    if since:
        p_q = p_q.where(Prospect.created_at >= since)
    prospects = list(db.execute(p_q).scalars())

    total_prospects = len(prospects)
    enriched = sum(1 for p in prospects if p.enriched_at is not None)
    qualified = sum(1 for p in prospects if p.qualified_at is not None)
    disqualified = sum(1 for p in prospects if p.status == "disqualified" or p.priority == "disqualified")
    high_priority = sum(1 for p in prospects if p.priority == "high")
    crm_synced = sum(1 for p in prospects if p.crm_synced_at is not None)

    drafts_q = select(EmailDraft).where(EmailDraft.organization_id == org_id)
    if since:
        drafts_q = drafts_q.where(EmailDraft.created_at >= since)
    drafts = list(db.execute(drafts_q).scalars())
    drafts_generated = len(drafts)
    approved_msgs = sum(1 for d in drafts if d.status in ("approved", "queued", "sent"))

    ev_q = select(OutboundEvent.event_type, func.count(OutboundEvent.id)).where(OutboundEvent.organization_id == org_id)
    if since:
        ev_q = ev_q.where(OutboundEvent.occurred_at >= since)
    ev_counts = {et: cnt for et, cnt in db.execute(ev_q.group_by(OutboundEvent.event_type)).all()}

    sent = ev_counts.get("sent", 0)
    replies = ev_counts.get("replied", 0) + ev_counts.get("positive_reply", 0) + ev_counts.get("negative_reply", 0)
    positive_replies = ev_counts.get("positive_reply", 0)
    meetings = ev_counts.get("meeting_booked", 0)

    opp_q = select(Opportunity).where(Opportunity.organization_id == org_id)
    if since:
        opp_q = opp_q.where(Opportunity.opened_at >= since)
    opps = list(db.execute(opp_q).scalars())
    open_pipeline = sum(o.amount for o in opps if o.stage not in ("closed_won", "closed_lost"))
    won_revenue = sum(o.amount for o in opps if o.stage == "closed_won")
    lost_count = sum(1 for o in opps if o.stage == "closed_lost")

    enrich_cost = db.execute(
        select(func.coalesce(func.sum(EnrichmentRecord.total_cost_usd), 0.0)).where(EnrichmentRecord.organization_id == org_id)
    ).scalar() or 0.0
    campaign_spend = db.execute(
        select(func.coalesce(func.sum(Campaign.spend_usd), 0.0)).where(Campaign.organization_id == org_id)
    ).scalar() or 0.0

    # Automation health
    exec_counts = {
        st: cnt for st, cnt in db.execute(
            select(AutomationExecution.status, func.count(AutomationExecution.id))
            .where(AutomationExecution.organization_id == org_id)
            .group_by(AutomationExecution.status)
        ).all()
    }

    return {
        "total_prospects": total_prospects,
        "enriched_prospects": enriched,
        "qualified_leads": qualified,
        "disqualified_leads": disqualified,
        "high_priority_leads": high_priority,
        "crm_synced": crm_synced,
        "crm_sync_rate": round(crm_synced / qualified, 4) if qualified else 0.0,
        "email_drafts_generated": drafts_generated,
        "approved_outbound_messages": approved_msgs,
        "messages_sent": sent,
        "replies": replies,
        "positive_replies": positive_replies,
        "meetings_booked": meetings,
        "opportunities_created": len(opps),
        "pipeline_value": round(open_pipeline, 2),
        "won_revenue": round(won_revenue, 2),
        "lost_opportunities": lost_count,
        "cost_per_enriched_lead": round(enrich_cost / enriched, 2) if enriched else 0.0,
        "cost_per_qualified_lead": round((enrich_cost + campaign_spend) / qualified, 2) if qualified else 0.0,
        "campaign_conversion_rate": round(meetings / sent, 4) if sent else 0.0,
        "automation_health": exec_counts,
        "active_signals": db.execute(
            select(func.count(BuyingSignal.id)).where(BuyingSignal.organization_id == org_id, BuyingSignal.is_active.is_(True))
        ).scalar() or 0,
    }


def funnel_metrics(db: Session, org_id: uuid.UUID) -> list[dict]:
    prospects = list(db.execute(select(Prospect).where(Prospect.organization_id == org_id)).scalars())
    stages = [
        ("Discovered", len(prospects)),
        ("Enriched", sum(1 for p in prospects if p.enriched_at is not None)),
        ("Qualified", sum(1 for p in prospects if p.qualified_at is not None)),
        ("CRM Synced", sum(1 for p in prospects if p.crm_synced_at is not None)),
        ("Outreach Approved", sum(1 for p in prospects if p.outreach_approved_at is not None)),
        ("Contacted", sum(1 for p in prospects if p.contacted_at is not None)),
        ("Replied", sum(1 for p in prospects if p.replied_at is not None)),
        ("Meeting Booked", sum(1 for p in prospects if p.meeting_booked_at is not None)),
        ("Opportunity", sum(1 for p in prospects if p.opportunity_at is not None)),
        ("Won", sum(1 for p in prospects if p.outcome == "won")),
        ("Lost", sum(1 for p in prospects if p.outcome == "lost")),
    ]
    out = []
    top = stages[0][1] or 1
    prev = stages[0][1]
    for idx, (name, count) in enumerate(stages):
        step_rate = round(count / prev, 4) if (idx > 0 and prev > 0) else (1.0 if idx == 0 and count > 0 else 0.0)
        out.append({
            "stage": name,
            "count": count,
            "pct_of_discovered": round(count / top, 4) if stages[0][1] else 0.0,
            "step_conversion_rate": step_rate,
        })
        if name != "Won":
            prev = count
    return out


def campaign_analytics(db: Session, org_id: uuid.UUID) -> list[dict]:
    campaigns = list(db.execute(select(Campaign).where(Campaign.organization_id == org_id).order_by(Campaign.created_at.desc())).scalars())
    rows = []
    for c in campaigns:
        ev = {et: cnt for et, cnt in db.execute(
            select(OutboundEvent.event_type, func.count(OutboundEvent.id))
            .where(OutboundEvent.organization_id == org_id, OutboundEvent.campaign_id == c.id)
            .group_by(OutboundEvent.event_type)
        ).all()}
        sent = ev.get("sent", 0)
        replies = ev.get("replied", 0) + ev.get("positive_reply", 0) + ev.get("negative_reply", 0)
        pos = ev.get("positive_reply", 0)
        mtgs = ev.get("meeting_booked", 0)
        opps = list(db.execute(select(Opportunity).where(Opportunity.organization_id == org_id, Opportunity.campaign_id == c.id)).scalars())
        rows.append({
            "campaign_id": str(c.id),
            "name": c.name,
            "status": c.status,
            "provider": c.provider,
            "spend_usd": c.spend_usd,
            "sent": sent,
            "opened": ev.get("opened", 0),
            "replies": replies,
            "positive_replies": pos,
            "meetings": mtgs,
            "reply_rate": round(replies / sent, 4) if sent else 0.0,
            "positive_reply_rate": round(pos / sent, 4) if sent else 0.0,
            "meeting_rate": round(mtgs / sent, 4) if sent else 0.0,
            "opportunities": len(opps),
            "pipeline_value": round(sum(o.amount for o in opps if o.stage not in ("closed_won", "closed_lost")), 2),
            "won_revenue": round(sum(o.amount for o in opps if o.stage == "closed_won"), 2),
            "is_demo": c.is_demo,
        })
    return rows


def revenue_analytics(db: Session, org_id: uuid.UUID) -> dict:
    opps = list(db.execute(select(Opportunity).where(Opportunity.organization_id == org_id)).scalars())
    by_stage: dict[str, dict] = {}
    for o in opps:
        b = by_stage.setdefault(o.stage, {"stage": o.stage, "count": 0, "amount": 0.0})
        b["count"] += 1
        b["amount"] = round(b["amount"] + o.amount, 2)

    # Last-touch attribution by campaign & discovery source
    by_source: dict[str, dict] = {}
    for o in opps:
        src = o.source or "direct"
        b = by_source.setdefault(src, {"source": src, "opportunities": 0, "pipeline": 0.0, "won_revenue": 0.0})
        b["opportunities"] += 1
        if o.stage == "closed_won":
            b["won_revenue"] = round(b["won_revenue"] + o.amount, 2)
        elif o.stage != "closed_lost":
            b["pipeline"] = round(b["pipeline"] + o.amount, 2)

    # Lead source performance
    prospects = list(db.execute(select(Prospect).where(Prospect.organization_id == org_id)).scalars())
    source_perf: dict[str, dict] = {}
    for p in prospects:
        s = p.discovery_source or "manual"
        b = source_perf.setdefault(s, {"source": s, "discovered": 0, "qualified": 0, "meetings": 0, "won": 0})
        b["discovered"] += 1
        if p.qualified_at:
            b["qualified"] += 1
        if p.meeting_booked_at:
            b["meetings"] += 1
        if p.outcome == "won":
            b["won"] += 1

    return {
        "attribution_rule": "Last-touch attribution: opportunity credited to the campaign/source that produced the meeting.",
        "stages": list(by_stage.values()),
        "attribution_by_source": list(by_source.values()),
        "lead_source_performance": list(source_perf.values()),
        "opportunities": [
            {
                "id": str(o.id), "name": o.name, "stage": o.stage, "amount": o.amount,
                "source": o.source, "lost_reason": o.lost_reason, "is_demo": o.is_demo,
            } for o in opps
        ],
    }


def compute_experiment_stats(db: Session, org_id: uuid.UUID, experiment_id: uuid.UUID) -> ExperimentResult:
    exp = db.execute(select(Experiment).where(Experiment.id == experiment_id, Experiment.organization_id == org_id)).scalar_one_or_none()
    if not exp:
        raise NotFound("Experiment not found")

    assignments = list(db.execute(select(ExperimentAssignment).where(ExperimentAssignment.experiment_id == exp.id)).scalars())
    ctrl_ids = [a.prospect_id for a in assignments if a.variant == "control"]
    trt_ids = [a.prospect_id for a in assignments if a.variant == "treatment"]

    def _conversions(pids: list[uuid.UUID]) -> int:
        if not pids:
            return 0
        if exp.success_metric == "meeting_rate":
            target_types = ["meeting_booked"]
        elif exp.success_metric == "positive_reply_rate":
            target_types = ["positive_reply"]
        else:
            target_types = ["replied", "positive_reply"]
        return db.execute(
            select(func.count(func.distinct(OutboundEvent.prospect_id))).where(
                OutboundEvent.organization_id == org_id,
                OutboundEvent.prospect_id.in_(pids),
                OutboundEvent.occurred_at >= exp.created_at,
                *([OutboundEvent.campaign_id == exp.campaign_id] if exp.campaign_id else []),
                OutboundEvent.event_type.in_(target_types),
            )
        ).scalar() or 0

    n1, x1 = len(ctrl_ids), _conversions(ctrl_ids)
    n2, x2 = len(trt_ids), _conversions(trt_ids)
    p1 = x1 / n1 if n1 else 0.0
    p2 = x2 / n2 if n2 else 0.0
    abs_lift = p2 - p1
    rel_lift = (abs_lift / p1) if p1 > 0 else None

    # Check normal-approximation assumptions: >=5 expected successes and failures in both arms
    assumptions_met = min(x1, n1 - x1, x2, n2 - x2) >= 5 and n1 >= 20 and n2 >= 20
    z_alpha = norm.ppf(1 - (1 - exp.confidence_level) / 2)

    if n1 > 0 and n2 > 0:
        se_diff = math.sqrt((p1 * (1 - p1) / n1) + (p2 * (1 - p2) / n2))
        ci_low = abs_lift - z_alpha * se_diff
        ci_high = abs_lift + z_alpha * se_diff
        p_pool = (x1 + x2) / (n1 + n2)
        se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
        p_val = float(2 * (1 - norm.cdf(abs(abs_lift) / se_pool))) if se_pool > 0 else 1.0
    else:
        ci_low = ci_high = p_val = None

    is_sig = bool(assumptions_met and p_val is not None and p_val < (1 - exp.confidence_level))
    notes = (
        "Two-proportion z-test assumptions met."
        if assumptions_met
        else "Sample size / expected counts too small for normal approximation; collect more observations before calling a winner."
    )

    res = ExperimentResult(
        experiment_id=exp.id,
        metric=exp.success_metric,
        control_n=n1,
        control_conversions=x1,
        treatment_n=n2,
        treatment_conversions=x2,
        control_rate=round(p1, 4),
        treatment_rate=round(p2, 4),
        absolute_lift=round(abs_lift, 4),
        relative_lift=round(rel_lift, 4) if rel_lift is not None else None,
        ci_low=round(ci_low, 4) if ci_low is not None else None,
        ci_high=round(ci_high, 4) if ci_high is not None else None,
        p_value=round(p_val, 4) if p_val is not None else None,
        test_used="two_proportion_z_test",
        assumptions_met=assumptions_met,
        is_significant=is_sig,
        notes=notes,
    )
    db.add(res)
    db.flush()
    return res


def export_prospects_csv(db: Session, org_id: uuid.UUID) -> str:
    prospects = list(db.execute(select(Prospect).where(Prospect.organization_id == org_id).order_by(Prospect.overall_score.desc().nullslast())).scalars())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["prospect_id", "full_name", "job_title", "email", "company", "industry", "employee_count", "country",
                "status", "priority", "overall_score", "icp_score", "intent_score", "ml_probability", "discovery_source", "is_demo"])
    for p in prospects:
        w.writerow([
            str(p.id), csv_safe(p.contact.full_name), csv_safe(p.contact.job_title), csv_safe(p.contact.email),
            csv_safe(p.company.name if p.company else ""), csv_safe(p.company.industry if p.company else ""),
            p.company.employee_count if p.company else "", csv_safe(p.company.country if p.company else ""),
            p.status, p.priority or "", p.overall_score or "", p.icp_score or "", p.intent_score or "",
            p.ml_probability or "", p.discovery_source, p.is_demo,
        ])
    return buf.getvalue()


def export_powerbi_xlsx(db: Session, org_id: uuid.UUID) -> bytes:
    """Multi-sheet Excel workbook structured for direct Power BI import (Prospects, Campaigns, Funnel, Opportunities)."""
    wb = openpyxl.Workbook()
    ws_p = wb.active
    ws_p.title = "Prospects"
    ws_p.append(["prospect_id", "full_name", "job_title", "company", "industry", "employees", "country", "status", "priority", "overall_score", "is_demo"])
    for p in db.execute(select(Prospect).where(Prospect.organization_id == org_id)).scalars():
        ws_p.append([
            str(p.id), csv_safe(p.contact.full_name), csv_safe(p.contact.job_title),
            csv_safe(p.company.name if p.company else ""), csv_safe(p.company.industry if p.company else ""),
            p.company.employee_count if p.company else None, csv_safe(p.company.country if p.company else ""),
            p.status, p.priority, p.overall_score, p.is_demo,
        ])

    ws_f = wb.create_sheet("Funnel")
    ws_f.append(["stage", "count", "pct_of_discovered", "step_conversion_rate"])
    for row in funnel_metrics(db, org_id):
        ws_f.append([row["stage"], row["count"], row["pct_of_discovered"], row["step_conversion_rate"]])

    ws_c = wb.create_sheet("Campaigns")
    ws_c.append(["campaign_id", "name", "status", "sent", "replies", "positive_replies", "meetings", "pipeline_value", "won_revenue"])
    for row in campaign_analytics(db, org_id):
        ws_c.append([row["campaign_id"], csv_safe(row["name"]), row["status"], row["sent"], row["replies"],
                     row["positive_replies"], row["meetings"], row["pipeline_value"], row["won_revenue"]])

    ws_o = wb.create_sheet("Opportunities")
    ws_o.append(["opportunity_id", "name", "stage", "amount", "source", "is_demo"])
    for o in db.execute(select(Opportunity).where(Opportunity.organization_id == org_id)).scalars():
        ws_o.append([str(o.id), csv_safe(o.name), o.stage, o.amount, csv_safe(o.source), o.is_demo])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
