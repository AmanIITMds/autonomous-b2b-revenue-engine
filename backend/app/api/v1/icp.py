from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.deps import Ctx, get_ctx, writer
from app.core.errors import Conflict
from app.models import ICPProfile
from app.schemas import ICPCreate
from app.services.activity import log_activity
from app.services.icp import activate, get_icp, normalize_weights

router = APIRouter(prefix="/icp", tags=["icp"])


def _ser(icp: ICPProfile) -> dict:
    return {
        "id": str(icp.id),
        "name": icp.name,
        "description": icp.description,
        "is_active": icp.is_active,
        "target_industries": icp.target_industries,
        "company_sizes": icp.company_sizes,
        "employee_min": icp.employee_min,
        "employee_max": icp.employee_max,
        "revenue_min": icp.revenue_min,
        "revenue_max": icp.revenue_max,
        "geographies": icp.geographies,
        "growth_stages": icp.growth_stages,
        "technologies": icp.technologies,
        "job_openings_keywords": icp.job_openings_keywords,
        "min_open_roles": icp.min_open_roles,
        "funding_stages": icp.funding_stages,
        "decision_maker_roles": icp.decision_maker_roles,
        "exclusions": icp.exclusions,
        "scoring_weights": icp.scoring_weights,
        "created_at": icp.created_at,
        "updated_at": icp.updated_at,
    }


@router.get("")
def list_icps(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(
        select(ICPProfile).where(ICPProfile.organization_id == ctx.org_id).order_by(ICPProfile.is_active.desc(), ICPProfile.created_at.desc())
    ).scalars().all()
    return {"items": [_ser(r) for r in rows]}


@router.post("", status_code=201)
def create_icp(body: ICPCreate, ctx: Ctx = Depends(writer)):
    dup = ctx.db.execute(select(ICPProfile).where(ICPProfile.organization_id == ctx.org_id, ICPProfile.name == body.name)).scalar_one_or_none()
    if dup:
        raise Conflict(f"ICP profile '{body.name}' already exists")
    data = body.model_dump()
    data["scoring_weights"] = normalize_weights(body.scoring_weights)
    icp = ICPProfile(organization_id=ctx.org_id, **data)
    ctx.db.add(icp)
    ctx.db.flush()
    if body.is_active:
        activate(ctx.db, ctx.org_id, icp)
    log_activity(ctx.db, ctx.org_id, "icp.created", f"Created ICP '{icp.name}'", entity_type="icp", entity_id=icp.id, actor_id=ctx.user.id)
    ctx.db.commit()
    ctx.db.refresh(icp)
    return _ser(icp)


@router.put("/{icp_id}")
def update_icp(icp_id: uuid.UUID, body: ICPCreate, ctx: Ctx = Depends(writer)):
    icp = get_icp(ctx.db, ctx.org_id, icp_id)
    data = body.model_dump()
    data["scoring_weights"] = normalize_weights(body.scoring_weights)
    for k, v in data.items():
        setattr(icp, k, v)
    if body.is_active:
        activate(ctx.db, ctx.org_id, icp)
    log_activity(ctx.db, ctx.org_id, "icp.updated", f"Updated ICP '{icp.name}'", entity_type="icp", entity_id=icp.id, actor_id=ctx.user.id)
    ctx.db.commit()
    ctx.db.refresh(icp)
    return _ser(icp)


@router.post("/{icp_id}/activate")
def activate_icp(icp_id: uuid.UUID, ctx: Ctx = Depends(writer)):
    icp = get_icp(ctx.db, ctx.org_id, icp_id)
    activate(ctx.db, ctx.org_id, icp)
    ctx.db.commit()
    return _ser(icp)


@router.post("/{icp_id}/duplicate", status_code=201)
def duplicate_icp(icp_id: uuid.UUID, ctx: Ctx = Depends(writer)):
    src = get_icp(ctx.db, ctx.org_id, icp_id)
    name = f"{src.name} (Copy)"
    i = 2
    while ctx.db.execute(select(ICPProfile).where(ICPProfile.organization_id == ctx.org_id, ICPProfile.name == name)).scalar_one_or_none():
        name = f"{src.name} (Copy {i})"
        i += 1
    dup = ICPProfile(
        organization_id=ctx.org_id, name=name, description=src.description, is_active=False,
        target_industries=list(src.target_industries), company_sizes=list(src.company_sizes),
        employee_min=src.employee_min, employee_max=src.employee_max, revenue_min=src.revenue_min, revenue_max=src.revenue_max,
        geographies=list(src.geographies), growth_stages=list(src.growth_stages), technologies=list(src.technologies),
        job_openings_keywords=list(src.job_openings_keywords), min_open_roles=src.min_open_roles,
        funding_stages=list(src.funding_stages), decision_maker_roles=list(src.decision_maker_roles),
        exclusions=dict(src.exclusions), scoring_weights=dict(src.scoring_weights),
    )
    ctx.db.add(dup)
    ctx.db.commit()
    ctx.db.refresh(dup)
    return _ser(dup)


@router.delete("/{icp_id}", status_code=204)
def delete_icp(icp_id: uuid.UUID, ctx: Ctx = Depends(writer)):
    icp = get_icp(ctx.db, ctx.org_id, icp_id)
    ctx.db.delete(icp)
    ctx.db.commit()
