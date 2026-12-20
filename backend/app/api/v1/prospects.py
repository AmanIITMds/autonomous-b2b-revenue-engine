from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import func, select

from app.core.config import settings
from app.core.deps import Ctx, get_ctx, writer
from app.core.errors import AppError, NotFound
from app.integrations.apollo.client import get_apollo
from app.models import EmailDraft, Contact, Organization, ImportBatch, Prospect, ProspectSource
from app.schemas import ApolloSearchRequest, BulkIdsRequest, ProspectCreate, ProspectUpdate, serialize_prospect
from app.services import enrichment as enrich_svc
from app.services import normalize as N
from app.services import prospects as P

router = APIRouter(prefix="/prospects", tags=["prospects"])


@router.get("")
def list_prospects(
    search: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    enrichment_status: str | None = None,
    industry: str | None = None,
    source: str | None = None,
    min_score: float | None = None,
    title: str | None = None,
    location: str | None = None,
    employee_min: int | None = None,
    employee_max: int | None = None,
    company_id: uuid.UUID | None = None,
    sort_by: str = "overall_score",
    sort_dir: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    ctx: Ctx = Depends(get_ctx),
):
    q = P.prospect_query(
        ctx.org_id, search=search, status=status, priority=priority, enrichment_status=enrichment_status,
        industry=industry, source=source, min_score=min_score, title=title, location=location,
        employee_min=employee_min, employee_max=employee_max, company_id=company_id,
    )
    total = ctx.db.execute(select(func.count()).select_from(q.subquery())).scalar() or 0
    col = P.SORTABLE.get(sort_by, Prospect.overall_score)
    order = col.desc().nullslast() if sort_dir.lower() == "desc" else col.asc().nullslast()
    rows = ctx.db.execute(q.order_by(order, Prospect.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [serialize_prospect(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=201)
def create_prospect(body: ProspectCreate, ctx: Ctx = Depends(writer)):
    res = P.ingest_record(ctx.db, ctx.org_id, body.model_dump(), source="manual", is_demo=ctx.org.is_demo)
    if res.error:
        raise AppError(res.error, code="validation_error", status_code=422)
    ctx.db.commit()
    ctx.db.refresh(res.prospect)
    return {"created": res.created, "duplicate": res.duplicate, "prospect": serialize_prospect(res.prospect)}


@router.post("/import", status_code=201)
async def import_prospects_csv(file: UploadFile = File(...), ctx: Ctx = Depends(writer)):
    data = await file.read(settings.max_upload_bytes + 1)
    text = P.validate_upload(file.filename, file.content_type, data)
    summary = P.import_csv(ctx.db, ctx.org_id, filename=file.filename or "upload.csv", text=text,
                           user_id=ctx.user.id, is_demo=ctx.org.is_demo)
    ctx.db.commit()
    b = summary.batch
    return {
        "batch_id": str(b.id), "filename": b.filename, "status": b.status,
        "total_rows": b.total_rows, "created_count": b.created_count,
        "duplicate_count": b.duplicate_count, "invalid_count": b.invalid_count,
        "errors": b.errors, "created_ids": [str(x) for x in summary.created_ids],
    }


@router.get("/import-batches")
def list_import_batches(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(
        select(ImportBatch).where(ImportBatch.organization_id == ctx.org_id).order_by(ImportBatch.created_at.desc()).limit(50)
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(b.id), "source": b.source, "filename": b.filename, "status": b.status,
                "total_rows": b.total_rows, "created_count": b.created_count,
                "duplicate_count": b.duplicate_count, "invalid_count": b.invalid_count,
                "errors": b.errors, "created_at": b.created_at,
            } for b in rows
        ]
    }


@router.post("/apollo-search")
def apollo_search(body: ApolloSearchRequest, ctx: Ctx = Depends(writer)):
    apollo = get_apollo()
    if not settings.sandbox and apollo.mode == "mock":
        raise AppError("Apollo is not connected", status_code=409)
    results = apollo.search_people(
        titles=body.titles, industries=body.industries, countries=body.countries,
        employee_min=body.employee_min, employee_max=body.employee_max, limit=body.limit,
    )
    imported = 0
    duplicates = 0
    if body.import_results and results:
        batch = ImportBatch(organization_id=ctx.org_id, source=f"apollo_{apollo.mode}", filename="apollo-search",
                            total_rows=len(results), created_by=ctx.user.id, is_demo=(apollo.mode == "mock"))
        ctx.db.add(batch)
        ctx.db.flush()
        for r in results:
            res = P.ingest_record(ctx.db, ctx.org_id, {
                "first_name": r.get("first_name"), "last_name": r.get("last_name"),
                "job_title": r.get("job_title"), "email": r.get("email"), "linkedin_url": r.get("linkedin_url"),
                "company": r.get("company_name"), "website": r.get("website") or r.get("domain"),
                "industry": r.get("industry"), "employee_count": r.get("employee_count"), "location": r.get("location"),
            }, source=f"apollo_{apollo.mode}" if apollo.mode == "mock" else "apollo", batch_id=batch.id,
                                  is_demo=bool(r.get("is_demo")))
            if res.created:
                imported += 1
            elif res.duplicate:
                duplicates += 1
        batch.created_count = imported
        batch.duplicate_count = duplicates
        ctx.db.commit()
    return {"mode": apollo.mode, "count": len(results), "imported": imported, "duplicates": duplicates, "items": results}


@router.post("/bulk-enrich")
def bulk_enrich(body: BulkIdsRequest, ctx: Ctx = Depends(writer)):
    records = []
    for pid in body.prospect_ids[:25]:
        try:
            rec = enrich_svc.run_enrichment(ctx.db, ctx.org_id, prospect_id=pid, actor_id=ctx.user.id)
            records.append({"prospect_id": str(pid), "enrichment_id": str(rec.id), "status": rec.status, "confidence": rec.confidence})
        except NotFound:
            records.append({"prospect_id": str(pid), "status": "not_found"})
    ctx.db.commit()
    return {"processed": len(records), "results": records}


@router.get("/{prospect_id}")
def get_prospect(prospect_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    p = ctx.db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == ctx.org_id)).scalar_one_or_none()
    if not p:
        raise NotFound("Prospect not found")
    sources = ctx.db.execute(select(ProspectSource).where(ProspectSource.prospect_id == p.id)).scalars().all()
    data = serialize_prospect(p)
    data["sources"] = [{"source_type": s.source_type, "source_ref": s.source_ref, "created_at": s.created_at} for s in sources]
    return data


@router.put("/{prospect_id}")
def update_prospect(prospect_id: uuid.UUID, body: ProspectUpdate, ctx: Ctx = Depends(writer)):
    ctx.db.scalar(select(Organization.id).where(Organization.id == ctx.org_id).with_for_update())
    p = ctx.db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == ctx.org_id)).scalar_one_or_none()
    if not p:
        raise NotFound("Prospect not found")
    if body.status is not None:
        p.status = body.status
    if body.job_title is not None:
        p.contact.job_title = N.clean_text(body.job_title, 200)
        p.contact.seniority = N.infer_seniority(p.contact.job_title)
    if body.email is not None:
        em = N.normalize_email(body.email)
        if not em:
            raise AppError("Invalid email format", status_code=422)
        if em != p.contact.email:
            if ctx.db.scalar(select(Contact.id).where(Contact.organization_id == ctx.org_id, Contact.email == em)):
                raise AppError("Email already in use", status_code=409)
            drafts = ctx.db.scalars(select(EmailDraft).where(EmailDraft.organization_id == ctx.org_id,
                EmailDraft.prospect_id == p.id).with_for_update()).all()
            if any(d.status in {"submitted", "submitting", "queued", "sent", "uncertain"} for d in drafts):
                raise AppError("Keep the original recipient for delivery tracking", status_code=409)
            for draft in drafts:
                if draft.status == "approved":
                    draft.status = "pending_approval"
                    draft.version += 1
            p.outreach_approved_at = None
        p.contact.email = em
        p.contact.email_status = N.email_quality(em, p.company.domain if p.company else None)
    if body.linkedin_url is not None:
        p.contact.linkedin_url = N.normalize_url(body.linkedin_url)
    ctx.db.commit()
    ctx.db.refresh(p)
    return serialize_prospect(p)
