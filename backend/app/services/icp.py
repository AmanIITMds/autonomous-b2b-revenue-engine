from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import DEFAULT_WEIGHTS, ICPProfile

WEIGHT_KEYS = list(DEFAULT_WEIGHTS.keys())

HRTECH_DEFAULT = dict(
    name="HRTech SaaS — Mid-Market & Enterprise",
    description=("Default ICP for an HR Management Software vendor: growing mid-market and large companies with active "
                 "hiring, modern collaboration stacks and accessible People/HR leadership."),
    target_industries=["Software & SaaS", "Fintech", "Healthcare", "Manufacturing", "Logistics", "Professional Services"],
    company_sizes=["mid-market", "large"],
    employee_min=200, employee_max=5000,
    revenue_min=20_000_000, revenue_max=1_500_000_000,
    geographies=["United States", "United Kingdom", "Germany", "Canada", "India", "Singapore", "Netherlands", "Ireland"],
    growth_stages=["growth", "late"],
    technologies=["Slack", "Microsoft 365", "Google Workspace", "Okta", "Salesforce", "NetSuite", "ADP", "BambooHR"],
    job_openings_keywords=["Account Executive", "Software Engineer", "HR", "People", "Recruiter"],
    min_open_roles=10,
    funding_stages=["Series B", "Series C", "Series D", "Private Equity"],
    decision_maker_roles=["Chief People Officer", "CHRO", "VP of People", "Head of HR", "HR Director",
                          "Head of Talent Acquisition", "Chief Financial Officer", "COO"],
    exclusions={"industries": ["Hospitality"], "countries": [], "domains": [], "keywords": ["staffing agency"]},
    scoring_weights=dict(DEFAULT_WEIGHTS),
)


def normalize_weights(weights: dict | None) -> dict:
    w = {k: float((weights or {}).get(k, DEFAULT_WEIGHTS[k])) for k in WEIGHT_KEYS}
    w = {k: max(0.0, v) for k, v in w.items()}
    total = sum(w.values())
    if total <= 0:
        return {k: float(v) for k, v in DEFAULT_WEIGHTS.items()}
    return {k: round(v * 100.0 / total, 4) for k, v in w.items()}


def create_default_icp(db: Session, org_id: uuid.UUID, *, active: bool = True) -> ICPProfile:
    icp = ICPProfile(organization_id=org_id, is_active=active, **HRTECH_DEFAULT)
    db.add(icp)
    db.flush()
    return icp


def get_icp(db: Session, org_id: uuid.UUID, icp_id: uuid.UUID) -> ICPProfile:
    icp = db.execute(select(ICPProfile).where(ICPProfile.id == icp_id, ICPProfile.organization_id == org_id)).scalar_one_or_none()
    if not icp:
        raise NotFound("ICP profile not found")
    return icp


def active_icp(db: Session, org_id: uuid.UUID) -> ICPProfile | None:
    icp = db.execute(select(ICPProfile).where(ICPProfile.organization_id == org_id, ICPProfile.is_active.is_(True))).scalars().first()
    if icp:
        return icp
    return db.execute(select(ICPProfile).where(ICPProfile.organization_id == org_id).order_by(ICPProfile.created_at)).scalars().first()


def activate(db: Session, org_id: uuid.UUID, icp: ICPProfile) -> None:
    for other in db.execute(select(ICPProfile).where(ICPProfile.organization_id == org_id)).scalars():
        other.is_active = other.id == icp.id
