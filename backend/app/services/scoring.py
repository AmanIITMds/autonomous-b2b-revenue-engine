"""Hybrid Lead-Scoring Engine + Optional scikit-learn Conversion Predictor.

Default scoring weights (sum to 100):
  icp_fit: 30 | buying_intent: 30 | company_growth: 15 | technology: 15 | engagement: 10
Each dimension is computed transparently with an explainable breakdown dictionary.

ML pipeline:
  Uses scikit-learn with a proper train/test split, compares LogisticRegression (baseline) vs
  GradientBoostingClassifier, reports ROC-AUC, precision, recall, F1, and Brier calibration score.
  Clearly distinguishes heuristic lead scores from ML probabilities, and explicitly states when
  training data is simulated vs real historical outcomes.
"""
from __future__ import annotations

import json
import math
import random
import uuid
from datetime import datetime, timezone

import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import BuyingSignal, Company, ICPProfile, LeadScore, OutboundEvent, Prospect, ScoringModel
from app.models.mixins import utcnow
from app.services.activity import log_activity
from app.services.icp import active_icp, normalize_weights
from app.services.normalize import company_size_band

ML_FEATURES = [
    "icp_fit_ratio",
    "intent_ratio",
    "growth_ratio",
    "tech_ratio",
    "engagement_ratio",
    "log_employees",
    "signal_count",
    "has_decision_maker",
]


def _classify(score: float) -> str:
    if score >= 80:
        return "high"
    if score >= 60:
        return "medium"
    if score >= 40:
        return "low"
    return "disqualified"


def _icp_fit_ratio(prospect: Prospect, icp: ICPProfile | None) -> tuple[float, dict, str | None]:
    c = prospect.company
    ct = prospect.contact
    if not icp:
        return 0.5, {"note": "No ICP configured; neutral 0.5 baseline"}, None

    ex = icp.exclusions or {}
    if c and c.industry and c.industry in (ex.get("industries") or []):
        return 0.0, {"excluded": f"Industry '{c.industry}' is in ICP exclusions"}, f"Excluded industry: {c.industry}"
    if c and c.country and c.country in (ex.get("countries") or []):
        return 0.0, {"excluded": f"Country '{c.country}' is in ICP exclusions"}, f"Excluded country: {c.country}"
    if c and c.domain and c.domain in (ex.get("domains") or []):
        return 0.0, {"excluded": f"Domain '{c.domain}' is in ICP exclusions"}, f"Excluded domain: {c.domain}"

    parts: dict[str, float] = {}
    # Industry (0.28)
    if not icp.target_industries:
        parts["industry"] = 1.0
    elif c and c.industry and c.industry in icp.target_industries:
        parts["industry"] = 1.0
    else:
        parts["industry"] = 0.2

    # Headcount (0.24)
    if c and c.employee_count is not None:
        lo = icp.employee_min or 0
        hi = icp.employee_max or 10_000_000
        if lo <= c.employee_count <= hi:
            parts["headcount"] = 1.0
        elif lo * 0.5 <= c.employee_count <= hi * 1.5:
            parts["headcount"] = 0.55
        else:
            parts["headcount"] = 0.15
    else:
        parts["headcount"] = 0.3

    # Revenue (0.14)
    if c and c.estimated_revenue is not None:
        rlo = icp.revenue_min or 0
        rhi = icp.revenue_max or 10**13
        parts["revenue"] = 1.0 if rlo <= c.estimated_revenue <= rhi else 0.35
    else:
        parts["revenue"] = 0.4

    # Geography (0.14)
    if not icp.geographies:
        parts["geography"] = 1.0
    elif c and c.country and c.country in icp.geographies:
        parts["geography"] = 1.0
    else:
        parts["geography"] = 0.25

    # Decision maker role (0.20)
    title = (ct.job_title or "").lower() if ct else ""
    dm_roles = [r.lower() for r in (icp.decision_maker_roles or [])]
    if dm_roles and any(r in title or title in r for r in dm_roles if title):
        parts["role"] = 1.0
    elif ct and ct.seniority in ("c_suite", "vp", "head"):
        parts["role"] = 0.75
    elif ct and ct.seniority == "director":
        parts["role"] = 0.55
    else:
        parts["role"] = 0.25

    ratio = (
        parts["industry"] * 0.28
        + parts["headcount"] * 0.24
        + parts["revenue"] * 0.14
        + parts["geography"] * 0.14
        + parts["role"] * 0.20
    )
    return round(ratio, 4), parts, None


def _intent_ratio(signals: list[BuyingSignal]) -> tuple[float, dict]:
    if not signals:
        return 0.1, {"signal_count": 0, "note": "No active buying signals recorded"}
    now = datetime.now(timezone.utc)
    weighted = 0.0
    details = []
    for s in signals:
        obs = s.observed_at if s.observed_at.tzinfo else s.observed_at.replace(tzinfo=timezone.utc)
        age_days = max(0, (now - obs).days)
        recency = math.exp(-age_days / 90.0)
        ev_mult = 1.0 if s.evidence_type == "EVIDENCE" else 0.65
        contrib = s.signal_strength * s.confidence * recency * ev_mult
        weighted += contrib
        details.append({"category": s.category, "strength": s.signal_strength, "recency": round(recency, 2), "contrib": round(contrib, 3)})
    ratio = min(1.0, weighted / 1.8)
    return round(ratio, 4), {"signal_count": len(signals), "top_signals": details[:4]}


def _growth_ratio(company: Company | None, signals: list[BuyingSignal], icp: ICPProfile | None) -> tuple[float, dict]:
    if not company:
        return 0.2, {"note": "No company record"}
    score = 0.15
    reasons: list[str] = []
    min_roles = (icp.min_open_roles if icp and icp.min_open_roles else 8)
    if company.open_roles and company.open_roles >= min_roles:
        score += 0.35
        reasons.append(f"{company.open_roles} open roles (>= {min_roles})")
    elif company.open_roles and company.open_roles >= 3:
        score += 0.18
        reasons.append(f"{company.open_roles} open roles")
    if company.growth_stage in ("growth", "early") or (icp and company.growth_stage in (icp.growth_stages or [])):
        score += 0.20
        reasons.append(f"Growth stage: {company.growth_stage}")
    growth_cats = {"SALES_HIRING", "ENGINEERING_HIRING", "FUNDING", "GEOGRAPHIC_EXPANSION", "ORGANIZATIONAL_GROWTH"}
    matched = [s.category for s in signals if s.category in growth_cats]
    if matched:
        score += min(0.30, 0.12 * len(matched))
        reasons.append(f"Growth signals: {', '.join(sorted(set(matched)))}")
    return round(min(1.0, score), 4), {"reasons": reasons}


def _tech_ratio(company: Company | None, icp: ICPProfile | None) -> tuple[float, dict]:
    if not company or not company.technologies:
        return 0.2, {"matched": [], "note": "No technology stack recorded"}
    target = set(t.lower() for t in (icp.technologies if icp else []))
    have = set(t.lower() for t in company.technologies)
    if not target:
        return 0.6, {"matched": list(company.technologies)[:5]}
    overlap = sorted(have & target)
    ratio = min(1.0, len(overlap) / max(1, min(4, len(target))))
    return round(max(0.15, ratio), 4), {"matched": overlap, "company_stack_size": len(have)}


def _engagement_ratio(db: Session, org_id: uuid.UUID, prospect: Prospect) -> tuple[float, dict]:
    events = list(db.execute(
        select(OutboundEvent).where(OutboundEvent.organization_id == org_id, OutboundEvent.prospect_id == prospect.id)
    ).scalars())
    if not events:
        return 0.0, {"events": 0}
    pts = 0.0
    counts: dict[str, int] = {}
    weights = {"opened": 0.15, "clicked": 0.25, "replied": 0.55, "positive_reply": 0.85, "meeting_booked": 1.0}
    for e in events:
        counts[e.event_type] = counts.get(e.event_type, 0) + 1
        pts = max(pts, weights.get(e.event_type, 0.05 if e.event_type == "sent" else 0.0))
    return round(min(1.0, pts), 4), {"events": len(events), "by_type": counts}


def _extract_features(icp_r: float, int_r: float, gr_r: float, tech_r: float, eng_r: float,
                      company: Company | None, signals: list[BuyingSignal], prospect: Prospect, icp: ICPProfile | None) -> list[float]:
    emp = company.employee_count if company and company.employee_count else 50
    title = (prospect.contact.job_title or "").lower() if prospect.contact else ""
    dm_roles = [r.lower() for r in (icp.decision_maker_roles if icp else [])]
    is_dm = 1.0 if (dm_roles and any(r in title for r in dm_roles)) else 0.0
    return [icp_r, int_r, gr_r, tech_r, eng_r, math.log1p(emp), float(len(signals)), is_dm]


def _active_ml_model(db: Session, org_id: uuid.UUID) -> ScoringModel | None:
    return db.execute(
        select(ScoringModel).where(ScoringModel.organization_id == org_id, ScoringModel.is_active.is_(True))
        .order_by(ScoringModel.created_at.desc())
    ).scalars().first()


def calculate_score(
    db: Session,
    org_id: uuid.UUID,
    prospect_id: uuid.UUID,
    *,
    icp_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
) -> LeadScore:
    prospect = db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == org_id)).scalar_one_or_none()
    if not prospect:
        raise NotFound("Prospect not found")
    icp = db.get(ICPProfile, icp_id) if icp_id else active_icp(db, org_id)
    if icp_id and (not icp or icp.organization_id != org_id):
        raise NotFound("Profile not found")
    weights = normalize_weights(icp.scoring_weights if icp else None)

    signals = []
    if prospect.company_id:
        signals = list(db.execute(
            select(BuyingSignal).where(
                BuyingSignal.organization_id == org_id,
                BuyingSignal.company_id == prospect.company_id,
                BuyingSignal.is_active.is_(True),
                BuyingSignal.review_status != "rejected",
            )
        ).scalars())

    icp_r, icp_b, disqual_reason = _icp_fit_ratio(prospect, icp)
    int_r, int_b = _intent_ratio(signals)
    gr_r, gr_b = _growth_ratio(prospect.company, signals, icp)
    tech_r, tech_b = _tech_ratio(prospect.company, icp)
    eng_r, eng_b = _engagement_ratio(db, org_id, prospect)

    if disqual_reason:
        icp_pts = intent_pts = growth_pts = tech_pts = eng_pts = total = 0.0
        priority = "disqualified"
    else:
        icp_pts = round(icp_r * weights["icp_fit"], 2)
        intent_pts = round(int_r * weights["buying_intent"], 2)
        growth_pts = round(gr_r * weights["company_growth"], 2)
        tech_pts = round(tech_r * weights["technology"], 2)
        eng_pts = round(eng_r * weights["engagement"], 2)
        total = round(min(100.0, icp_pts + intent_pts + growth_pts + tech_pts + eng_pts), 2)
        priority = _classify(total)

    ml_model = _active_ml_model(db, org_id)
    ml_prob = None
    if ml_model and ml_model.artifact:
        try:
            feats = np.array([_extract_features(icp_r, int_r, gr_r, tech_r, eng_r, prospect.company, signals, prospect, icp)])
            ml_prob = round(predict_artifact(ml_model.artifact, feats[0]), 4)
        except Exception:
            ml_prob = None

    ls = LeadScore(
        organization_id=org_id,
        prospect_id=prospect.id,
        icp_profile_id=icp.id if icp else None,
        scoring_model_id=ml_model.id if ml_model else None,
        icp_fit=icp_pts,
        buying_intent=intent_pts,
        company_growth=growth_pts,
        technology=tech_pts,
        engagement=eng_pts,
        total=total,
        priority=priority,
        weights=weights,
        breakdown={
            "icp_fit": {"score": icp_pts, "max": weights["icp_fit"], "ratio": icp_r, "details": icp_b},
            "buying_intent": {"score": intent_pts, "max": weights["buying_intent"], "ratio": int_r, "details": int_b},
            "company_growth": {"score": growth_pts, "max": weights["company_growth"], "ratio": gr_r, "details": gr_b},
            "technology": {"score": tech_pts, "max": weights["technology"], "ratio": tech_r, "details": tech_b},
            "engagement": {"score": eng_pts, "max": weights["engagement"], "ratio": eng_r, "details": eng_b},
            "size_band": company_size_band(prospect.company.employee_count) if prospect.company else None,
        },
        ml_probability=ml_prob,
    )
    db.add(ls)

    prospect.icp_profile_id = icp.id if icp else None
    prospect.icp_score = round(icp_r * 100, 1)
    prospect.intent_score = round(int_r * 100, 1)
    prospect.overall_score = total
    prospect.priority = priority
    prospect.ml_probability = ml_prob
    prospect.disqualification_reason = disqual_reason
    if priority in ("high", "medium"):
        if not prospect.qualified_at:
            prospect.qualified_at = utcnow()
        if prospect.status in ("new", "enriched"):
            prospect.status = "qualified"
    elif priority == "disqualified":
        prospect.status = "disqualified"

    log_activity(
        db, org_id, "scoring.calculated",
        f"Scored {prospect.contact.full_name}: {total}/100 ({priority})",
        entity_type="prospect", entity_id=prospect.id, actor_id=actor_id, is_demo=prospect.is_demo,
    )
    return ls


def train_conversion_model(db: Session, org_id: uuid.UUID, *, use_simulated_if_sparse: bool = True) -> ScoringModel:
    """Train and evaluate LogisticRegression (baseline) vs GradientBoostingClassifier.

    Uses real historical won/lost prospects when >=30 labeled examples exist; otherwise clearly labels
    the dataset as `simulated` so users never confuse synthetic training with real conversion data.
    """
    labeled = list(db.execute(
        select(Prospect).where(Prospect.organization_id == org_id, Prospect.outcome.in_(["won", "lost"]))
    ).scalars())

    icp = active_icp(db, org_id)
    X_rows: list[list[float]] = []
    y_rows: list[int] = []
    source = "historical"

    wins = sum(p.outcome == "won" for p in labeled)
    if len(labeled) >= 30 and min(wins, len(labeled) - wins) >= 4 and not any(p.is_demo for p in labeled):
        for p in labeled:
            sigs = list(db.execute(select(BuyingSignal).where(BuyingSignal.organization_id == org_id, BuyingSignal.company_id == p.company_id, BuyingSignal.is_active.is_(True))).scalars()) if p.company_id else []
            icp_r, _, _ = _icp_fit_ratio(p, icp)
            int_r, _ = _intent_ratio(sigs)
            gr_r, _ = _growth_ratio(p.company, sigs, icp)
            tech_r, _ = _tech_ratio(p.company, icp)
            eng_r, _ = _engagement_ratio(db, org_id, p)
            X_rows.append(_extract_features(icp_r, int_r, gr_r, tech_r, eng_r, p.company, sigs, p, icp))
            y_rows.append(1 if p.outcome == "won" else 0)
        notes = f"Trained on {len(labeled)} historical won/lost prospects."
    else:
        if not use_simulated_if_sparse:
            raise ValueError("Insufficient historical won/lost records (need >= 30 real outcomes with >= 4 per class)")
        source = "simulated"
        rng = random.Random(42)
        for _ in range(320):
            icp_r = rng.betavariate(2.2, 2.0)
            int_r = rng.betavariate(1.8, 2.2)
            gr_r = rng.betavariate(2.0, 2.5)
            tech_r = rng.betavariate(2.0, 2.2)
            eng_r = rng.betavariate(1.3, 3.0)
            emp = int(math.exp(rng.uniform(3.5, 9.0)))
            sigs_n = float(rng.randint(0, 6))
            is_dm = 1.0 if rng.random() < 0.55 else 0.0
            logit = -2.8 + 2.2 * icp_r + 2.5 * int_r + 1.1 * gr_r + 0.8 * tech_r + 1.6 * eng_r + 0.6 * is_dm + rng.gauss(0, 0.35)
            prob = 1.0 / (1.0 + math.exp(-logit))
            y = 1 if rng.random() < prob else 0
            X_rows.append([icp_r, int_r, gr_r, tech_r, eng_r, math.log1p(emp), sigs_n, is_dm])
            y_rows.append(y)
        notes = (
            f"Insufficient real won/lost records ({len(labeled)} < 30). "
            "Trained on 320 explicitly labelled SIMULATED records for pipeline demonstration."
        )

    X = np.array(X_rows)
    y = np.array(y_rows)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

    baseline = Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=500, random_state=42))])
    baseline.fit(X_train, y_train)
    b_prob = baseline.predict_proba(X_test)[:, 1]
    b_pred = (b_prob >= 0.5).astype(int)

    gb = GradientBoostingClassifier(n_estimators=80, max_depth=3, random_state=42)
    gb.fit(X_train, y_train)
    g_prob = gb.predict_proba(X_test)[:, 1]
    g_pred = (g_prob >= 0.5).astype(int)

    def _metrics(y_true, prob, pred):
        return {
            "roc_auc": round(float(roc_auc_score(y_true, prob)), 4),
            "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
            "brier_score": round(float(brier_score_loss(y_true, prob)), 4),
        }

    b_metrics = _metrics(y_test, b_prob, b_pred)
    g_metrics = _metrics(y_test, g_prob, g_pred)

    frac_pos, mean_pred = calibration_curve(y_test, g_prob, n_bins=5, strategy="quantile")
    cal_data = {"mean_predicted": [round(float(x), 3) for x in mean_pred], "fraction_positive": [round(float(x), 3) for x in frac_pos]}

    # Deactivate older models
    for old in db.execute(select(ScoringModel).where(ScoringModel.organization_id == org_id)).scalars():
        old.is_active = False

    last_ver = db.execute(select(func.max(ScoringModel.version)).where(ScoringModel.organization_id == org_id)).scalar() or 0
    artifact = export_artifact(gb)

    model = ScoringModel(
        organization_id=org_id,
        name="Conversion Propensity (GBDT vs LogReg Baseline)",
        version=last_ver + 1,
        model_type="GradientBoostingClassifier",
        status="trained",
        is_active=True,
        training_data_source=source,
        n_train=len(X_train),
        n_test=len(X_test),
        feature_names=ML_FEATURES,
        metrics=g_metrics,
        baseline_metrics=b_metrics,
        calibration=cal_data,
        is_calibrated=False,
        notes=notes,
        artifact=artifact,
    )
    db.add(model)
    db.flush()
    return model


def export_artifact(model: GradientBoostingClassifier) -> bytes:
    """Store only numeric tree data for binary log-loss GBDT with the default prior."""
    prior = model.init_.class_prior_
    trees = []
    for estimator in model.estimators_[:, 0]:
        tree = estimator.tree_
        trees.append(list(zip(tree.children_left.tolist(), tree.children_right.tolist(),
                              tree.feature.tolist(), tree.threshold.tolist(), tree.value[:, 0, 0].tolist())))
    return json.dumps({"format": "gbdt-1", "base": math.log(prior[1] / prior[0]),
                       "rate": model.learning_rate, "trees": trees}, allow_nan=False).encode()


def predict_artifact(data: bytes, row) -> float:
    model = json.loads(data)
    if model["format"] != "gbdt-1":
        raise ValueError("Retrain the model")
    values = np.asarray(row, dtype=np.float32)
    score = model["base"]
    for tree in model["trees"]:
        node = 0
        for _ in range(len(tree)):
            left, right, feature, threshold, value = tree[node]
            if left == -1:
                score += model["rate"] * value
                break
            node = left if float(values[feature]) <= threshold else right
        else:
            raise ValueError("Malformed model")
    return 1 / (1 + math.exp(-score))
