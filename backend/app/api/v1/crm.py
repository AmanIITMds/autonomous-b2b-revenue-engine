from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.core.config import settings
from app.core.deps import Ctx, get_ctx, writer
from app.integrations.hubspot.client import get_hubspot
from app.models import CRMSyncRecord, Deal, Prospect
from app.schemas import CRMSyncRequest
from app.services.crm import sync_prospect_to_crm

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/status")
def crm_status(ctx: Ctx = Depends(get_ctx)):
    hs = get_hubspot()
    success_cnt = ctx.db.execute(
        select(func.count(CRMSyncRecord.id)).where(CRMSyncRecord.organization_id == ctx.org_id, CRMSyncRecord.status == "success")
    ).scalar() or 0
    failed_cnt = ctx.db.execute(
        select(func.count(CRMSyncRecord.id)).where(CRMSyncRecord.organization_id == ctx.org_id, CRMSyncRecord.status == "failed")
    ).scalar() or 0
    last_ok = ctx.db.execute(
        select(CRMSyncRecord.created_at).where(CRMSyncRecord.organization_id == ctx.org_id, CRMSyncRecord.status == "success")
        .order_by(CRMSyncRecord.created_at.desc())
    ).scalars().first()
    return {
        "provider": hs.provider_label,
        "mode": hs.mode,
        "configured": settings.provider_configured("hubspot"),
        "auto_sync": bool((ctx.org.settings or {}).get("auto_crm_sync", False)),
        "successful_records": success_cnt,
        "failed_records": failed_cnt,
        "last_success_at": last_ok,
    }


@router.post("/sync")
def sync_crm(body: CRMSyncRequest, ctx: Ctx = Depends(writer)):
    all_recs = []
    for pid in body.prospect_ids:
        recs = sync_prospect_to_crm(
            ctx.db, ctx.org_id, pid, create_deal=body.create_deal,
            deal_amount=body.deal_amount, triggered_by="manual", actor_id=ctx.user.id,
        )
        all_recs.extend(recs)
    ctx.db.commit()
    return {
        "synced_count": len(all_recs),
        "records": [
            {
                "id": str(r.id), "prospect_id": str(r.prospect_id) if r.prospect_id else None,
                "object_type": r.object_type, "operation": r.operation, "status": r.status,
                "provider": r.provider, "external_id": r.external_id, "error_message": r.error_message,
                "created_at": r.created_at,
            } for r in all_recs
        ],
    }


@router.get("/history")
def crm_history(status: str | None = None, ctx: Ctx = Depends(get_ctx)):
    q = select(CRMSyncRecord, Prospect).outerjoin(Prospect, CRMSyncRecord.prospect_id == Prospect.id).where(
        CRMSyncRecord.organization_id == ctx.org_id
    )
    if status:
        q = q.where(CRMSyncRecord.status == status)
    rows = ctx.db.execute(q.order_by(CRMSyncRecord.created_at.desc()).limit(100)).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "prospect_id": str(r.prospect_id) if r.prospect_id else None,
                "prospect_name": p.contact.full_name if p and p.contact else None,
                "company_name": p.company.name if p and p.company else None,
                "object_type": r.object_type,
                "operation": r.operation,
                "status": r.status,
                "provider": r.provider,
                "external_id": r.external_id,
                "error_message": r.error_message,
                "triggered_by": r.triggered_by,
                "is_demo": r.is_demo,
                "created_at": r.created_at,
            } for r, p in rows
        ]
    }


@router.get("/deals")
def list_deals(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(select(Deal).where(Deal.organization_id == ctx.org_id).order_by(Deal.created_at.desc())).scalars().all()
    return {
        "items": [
            {
                "id": str(d.id), "name": d.name, "stage": d.stage, "amount": d.amount,
                "provider": d.provider, "external_id": d.external_id, "is_demo": d.is_demo, "created_at": d.created_at,
            } for d in rows
        ]
    }
