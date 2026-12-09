"""Prospect ingestion: normalization, validation, deduplication and source tracking."""
from __future__ import annotations

import csv
import io
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.models import Company, Contact, ImportBatch, Prospect, ProspectSource
from app.services import normalize as N
from app.services.activity import log_activity

HEADER_ALIASES = {
    "email": ["email", "email address", "work email", "business email", "e-mail"],
    "first_name": ["first name", "firstname", "first_name", "given name"],
    "last_name": ["last name", "lastname", "last_name", "surname", "family name"],
    "full_name": ["name", "full name", "full_name", "contact name", "contact"],
    "job_title": ["title", "job title", "job_title", "position", "role"],
    "company": ["company", "company name", "company_name", "organization", "account"],
    "website": ["website", "company website", "domain", "company domain", "url"],
    "linkedin_url": ["linkedin", "linkedin url", "linkedin_url", "linkedin profile"],
    "industry": ["industry", "sector"],
    "employee_count": ["employees", "employee count", "employee_count", "company size", "headcount"],
    "location": ["location", "city", "country", "region"],
}
ALLOWED_CONTENT_TYPES = {"text/csv", "application/vnd.ms-excel", "text/plain", "application/csv", "application/octet-stream"}


@dataclass
class IngestResult:
    prospect: Prospect | None
    created: bool
    duplicate: bool = False
    error: str | None = None


@dataclass
class ImportSummary:
    batch: ImportBatch
    created_ids: list[uuid.UUID] = field(default_factory=list)


def _map_headers(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for h in headers:
        key = (h or "").strip().lower().replace("_", " ") if h else ""
        for canonical, aliases in HEADER_ALIASES.items():
            if key in [a.replace("_", " ") for a in aliases] and canonical not in mapping.values():
                mapping[h] = canonical
                break
    return mapping


def upsert_company(db: Session, org_id: uuid.UUID, *, name: str | None, website: str | None, industry: str | None = None,
                   employee_count: int | None = None, location: str | None = None, is_demo: bool = False) -> Company | None:
    domain = N.normalize_domain(website) if website else None
    company = None
    if domain:
        company = db.execute(select(Company).where(Company.organization_id == org_id, Company.domain == domain)).scalar_one_or_none()
    if not company and name:
        company = db.execute(select(Company).where(Company.organization_id == org_id,
                                                   func.lower(Company.name) == name.lower())).scalars().first()
    if company:
        # fill-only update: never overwrite existing values with imported ones
        if not company.domain and domain:
            company.domain = domain
        for attr, val in (("industry", industry), ("employee_count", employee_count), ("headquarters", location)):
            if val and not getattr(company, attr):
                setattr(company, attr, val)
                company.field_sources = {**(company.field_sources or {}), attr: {"provider": "import", "confidence": 0.6}}
        return company
    if not name and not domain:
        return None
    sources = {k: {"provider": "import", "confidence": 0.6} for k, v in
               (("industry", industry), ("employee_count", employee_count), ("headquarters", location)) if v}
    company = Company(organization_id=org_id, name=name or domain, domain=domain,
                      website=N.normalize_url(website) if website else (f"https://{domain}" if domain else None),
                      industry=industry, employee_count=employee_count, headquarters=location, is_demo=is_demo,
                      field_sources=sources)
    db.add(company)
    db.flush()
    return company


def ingest_record(db: Session, org_id: uuid.UUID, rec: dict, *, source: str, source_ref: str | None = None,
                  batch_id: uuid.UUID | None = None, is_demo: bool = False) -> IngestResult:
    """Validate + dedupe + persist one prospect record. Dedup keys: email (exact), else name+company."""
    email_raw = N.clean_text(rec.get("email"), 320)
    email = N.normalize_email(email_raw) if email_raw else None
    if email_raw and not email:
        return IngestResult(None, False, error=f"Invalid email format: {email_raw[:60]}")
    first, last = N.clean_text(rec.get("first_name"), 100), N.clean_text(rec.get("last_name"), 100)
    full = N.clean_text(rec.get("full_name"), 220)
    if full and not (first or last):
        first, last = N.split_name(full)
    full = full or " ".join(x for x in [first, last] if x) or None
    company_name = N.clean_text(rec.get("company"), 250)
    website = N.clean_text(rec.get("website"), 500)
    if not full and not email:
        return IngestResult(None, False, error="Row needs at least a contact name or an email")
    if not email and not (company_name or website):
        return IngestResult(None, False, error="Rows without email need a company name or website for deduplication")
    if website and not N.normalize_domain(website):
        return IngestResult(None, False, error=f"Invalid website/domain: {website[:60]}")
    linkedin = N.normalize_url(N.clean_text(rec.get("linkedin_url"), 500))
    if linkedin and "linkedin." not in linkedin:
        linkedin = None

    if not website and email:
        dom = email.split("@", 1)[1]
        if dom not in N.FREE_DOMAINS:
            website = dom

    company = upsert_company(db, org_id, name=company_name, website=website, industry=N.clean_text(rec.get("industry"), 150),
                             employee_count=N.parse_int(rec.get("employee_count")), location=N.clean_text(rec.get("location"), 200),
                             is_demo=is_demo)

    # ---- dedup contact ----
    contact = None
    if email:
        contact = db.execute(select(Contact).where(Contact.organization_id == org_id, Contact.email == email)).scalar_one_or_none()
    if not contact and full and company:
        contact = db.execute(select(Contact).where(Contact.organization_id == org_id, Contact.company_id == company.id,
                                                   func.lower(Contact.full_name) == full.lower())).scalars().first()
    if contact:
        prospect = db.execute(select(Prospect).where(Prospect.organization_id == org_id, Prospect.contact_id == contact.id)).scalar_one_or_none()
        if prospect:
            db.add(ProspectSource(organization_id=org_id, prospect_id=prospect.id, import_batch_id=batch_id,
                                  source_type=source, source_ref=source_ref, raw_record={"duplicate_of": str(prospect.id)}))
            return IngestResult(prospect, False, duplicate=True)

    title = N.clean_text(rec.get("job_title"), 200)
    if not contact:
        contact = Contact(organization_id=org_id, company_id=company.id if company else None, first_name=first, last_name=last,
                          full_name=full or email, job_title=title, seniority=N.infer_seniority(title), email=email,
                          email_status=N.email_quality(email, company.domain if company else None), linkedin_url=linkedin,
                          location=N.clean_text(rec.get("location"), 200), is_demo=is_demo,
                          field_sources={k: {"provider": source, "confidence": 0.6} for k, v in
                                         (("job_title", title), ("email", email), ("linkedin_url", linkedin)) if v})
        db.add(contact)
        db.flush()
    prospect = Prospect(organization_id=org_id, contact_id=contact.id, company_id=company.id if company else None,
                        discovery_source=source, is_demo=is_demo, status="new", enrichment_status="pending")
    db.add(prospect)
    db.flush()
    safe_raw = {k: (str(v)[:200] if v is not None else None) for k, v in rec.items()}
    db.add(ProspectSource(organization_id=org_id, prospect_id=prospect.id, import_batch_id=batch_id, source_type=source,
                          source_ref=source_ref, raw_record=safe_raw))
    return IngestResult(prospect, True)


def validate_upload(filename: str | None, content_type: str | None, data: bytes) -> str:
    if not filename or not filename.lower().endswith(".csv"):
        raise AppError("Only .csv files are accepted", code="invalid_file_type", status_code=415)
    if content_type and content_type.split(";")[0].strip().lower() not in ALLOWED_CONTENT_TYPES:
        raise AppError(f"Unsupported content type {content_type}", code="invalid_file_type", status_code=415)
    if len(data) == 0:
        raise AppError("Uploaded file is empty", code="empty_file")
    if len(data) > settings.max_upload_bytes:
        raise AppError("File exceeds maximum upload size", code="file_too_large", status_code=413)
    if b"\x00" in data[:4096]:
        raise AppError("Binary content detected; upload a plain-text CSV", code="invalid_file_type", status_code=415)
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("latin-1")
        except UnicodeDecodeError as exc:
            raise AppError("Could not decode CSV (use UTF-8)", code="invalid_encoding") from exc


def import_csv(db: Session, org_id: uuid.UUID, *, filename: str, text: str, user_id: uuid.UUID | None,
               is_demo: bool = False) -> ImportSummary:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise AppError("CSV has no header row", code="invalid_csv")
    mapping = _map_headers(reader.fieldnames)
    mapped = set(mapping.values())
    if "email" not in mapped and not ({"full_name"} & mapped or {"first_name", "last_name"} <= mapped):
        raise AppError("CSV must include an 'email' column or contact name columns", code="invalid_csv",
                       details={"detected_columns": reader.fieldnames[:30]})
    batch = ImportBatch(organization_id=org_id, source="csv", filename=N.clean_text(filename, 255), status="processing",
                        created_by=user_id, is_demo=is_demo)
    db.add(batch)
    db.flush()
    summary = ImportSummary(batch=batch)
    errors: list[dict] = []
    for i, row in enumerate(reader, start=2):
        if batch.total_rows >= settings.max_import_rows:
            errors.append({"row": i, "error": f"Row limit {settings.max_import_rows} reached; remaining rows skipped"})
            break
        batch.total_rows += 1
        rec = {mapping[k]: v for k, v in row.items() if k in mapping}
        with db.begin_nested():
            res = ingest_record(db, org_id, rec, source="csv", source_ref=filename, batch_id=batch.id, is_demo=is_demo)
        if res.error:
            batch.invalid_count += 1
            if len(errors) < 200:
                errors.append({"row": i, "error": res.error})
        elif res.duplicate:
            batch.duplicate_count += 1
        elif res.created and res.prospect:
            batch.created_count += 1
            summary.created_ids.append(res.prospect.id)
    batch.errors = errors
    batch.status = "completed"
    log_activity(db, org_id, "prospects.imported",
                 f"CSV '{batch.filename}': {batch.created_count} new, {batch.duplicate_count} duplicates, {batch.invalid_count} invalid",
                 entity_type="import_batch", entity_id=batch.id, actor_id=user_id, is_demo=is_demo)
    return summary


def prospect_query(org_id: uuid.UUID, *, search: str | None = None, status: str | None = None, priority: str | None = None,
                   enrichment_status: str | None = None, industry: str | None = None, source: str | None = None,
                   min_score: float | None = None, title: str | None = None, location: str | None = None,
                   employee_min: int | None = None, employee_max: int | None = None, company_id: uuid.UUID | None = None):
    q = select(Prospect).join(Contact, Prospect.contact_id == Contact.id).outerjoin(Company, Prospect.company_id == Company.id) \
        .where(Prospect.organization_id == org_id)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(Contact.full_name).like(like), func.lower(Contact.email).like(like),
                        func.lower(Company.name).like(like), func.lower(Contact.job_title).like(like)))
    if status:
        q = q.where(Prospect.status.in_(status.split(",")))
    if priority:
        q = q.where(Prospect.priority.in_(priority.split(",")))
    if enrichment_status:
        q = q.where(Prospect.enrichment_status.in_(enrichment_status.split(",")))
    if industry:
        q = q.where(Company.industry.in_(industry.split(",")))
    if source:
        q = q.where(Prospect.discovery_source.in_(source.split(",")))
    if min_score is not None:
        q = q.where(Prospect.overall_score >= min_score)
    if title:
        q = q.where(func.lower(Contact.job_title).like(f"%{title.lower()}%"))
    if location:
        like = f"%{location.lower()}%"
        q = q.where(or_(func.lower(Company.country).like(like), func.lower(Company.headquarters).like(like), func.lower(Contact.location).like(like)))
    if employee_min is not None:
        q = q.where(Company.employee_count >= employee_min)
    if employee_max is not None:
        q = q.where(Company.employee_count <= employee_max)
    if company_id:
        q = q.where(Prospect.company_id == company_id)
    return q


SORTABLE = {
    "overall_score": Prospect.overall_score, "icp_score": Prospect.icp_score, "intent_score": Prospect.intent_score,
    "created_at": Prospect.created_at, "name": Contact.full_name, "company": Company.name, "status": Prospect.status,
    "employee_count": Company.employee_count,
}
