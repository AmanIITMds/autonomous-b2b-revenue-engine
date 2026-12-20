"""HubSpot CRM synchronization service (supports live HubSpot & clearly-labelled simulated HubSpot)."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, NotFound
from app.integrations.base import ProviderError
from app.integrations.hubspot.client import get_hubspot
from app.models import CRMSyncRecord, Deal, Prospect
from app.models.mixins import utcnow
from app.services.activity import log_activity


def sync_prospect_to_crm(
    db: Session,
    org_id: uuid.UUID,
    prospect_id: uuid.UUID,
    *,
    create_deal: bool = False,
    deal_amount: float | None = None,
    triggered_by: str = "manual",
    actor_id: uuid.UUID | None = None,
) -> list[CRMSyncRecord]:
    prospect = db.execute(select(Prospect).where(Prospect.id == prospect_id, Prospect.organization_id == org_id)).scalar_one_or_none()
    if not prospect:
        raise NotFound("Prospect not found")

    hs = get_hubspot()
    if not settings.sandbox and (hs.mode == "mock" or prospect.is_demo):
        raise AppError("Configure HubSpot and select a real prospect", status_code=409)
    contact = prospect.contact
    company = prospect.company
    records: list[CRMSyncRecord] = []
    company_ext_id: str | None = None
    contact_ext_id: str | None = None

    # 1. Company sync
    if company:
        comp_props = {k: v for k, v in {
            "name": company.name,
            "domain": company.domain,
            "industry": company.industry,
            "numberofemployees": str(company.employee_count) if company.employee_count else None,
            "city": company.headquarters,
        }.items() if v is not None}
        try:
            company_ext_id, op = hs.upsert_company(comp_props)
            rec = CRMSyncRecord(
                organization_id=org_id, prospect_id=prospect.id, company_id=company.id,
                object_type="company", operation=op, status="success", provider=hs.provider_label,
                external_id=company_ext_id, request_payload=comp_props,
                response_payload={"external_id": company_ext_id, "simulated": hs.mode == "mock"},
                idempotency_key=f"company:{company.id}:{hs.provider_label}",
                triggered_by=triggered_by, is_demo=prospect.is_demo,
            )
            db.add(rec)
            records.append(rec)
        except ProviderError as exc:
            rec = CRMSyncRecord(
                organization_id=org_id, prospect_id=prospect.id, company_id=company.id,
                object_type="company", operation="create", status="failed", provider=hs.provider_label,
                error_message=exc.message, request_payload=comp_props,
                attempt=getattr(exc, "attempts", 1), triggered_by=triggered_by, is_demo=prospect.is_demo,
            )
            db.add(rec)
            records.append(rec)

    # 2. Contact sync
    cont_props = {k: v for k, v in {
        "email": contact.email,
        "firstname": contact.first_name or contact.full_name,
        "lastname": contact.last_name or "",
        "jobtitle": contact.job_title,
        "lifecyclestage": "salesqualifiedlead" if prospect.priority == "high" else "marketingqualifiedlead",
        "hs_lead_status": "OPEN" if prospect.status in ("qualified", "crm_synced") else "NEW",
    }.items() if v not in (None, "")}

    contact_ok = False
    try:
        contact_ext_id, op = hs.upsert_contact(cont_props)
        rec = CRMSyncRecord(
            organization_id=org_id, prospect_id=prospect.id, company_id=company.id if company else None,
            object_type="contact", operation=op, status="success", provider=hs.provider_label,
            external_id=contact_ext_id, request_payload=cont_props,
            response_payload={"external_id": contact_ext_id, "simulated": hs.mode == "mock"},
            idempotency_key=f"contact:{contact.id}:{hs.provider_label}",
            triggered_by=triggered_by, is_demo=prospect.is_demo,
        )
        db.add(rec)
        records.append(rec)
        contact_ok = True
    except ProviderError as exc:
        rec = CRMSyncRecord(
            organization_id=org_id, prospect_id=prospect.id, company_id=company.id if company else None,
            object_type="contact", operation="create", status="failed", provider=hs.provider_label,
            error_message=exc.message, request_payload=cont_props,
            attempt=getattr(exc, "attempts", 1), triggered_by=triggered_by, is_demo=prospect.is_demo,
        )
        db.add(rec)
        records.append(rec)

    # 3. Association
    if contact_ok and contact_ext_id and company_ext_id:
        try:
            hs.associate_contact_company(contact_ext_id, company_ext_id)
            rec = CRMSyncRecord(
                organization_id=org_id, prospect_id=prospect.id, company_id=company.id if company else None,
                object_type="association", operation="associate", status="success", provider=hs.provider_label,
                external_id=f"{contact_ext_id}->{company_ext_id}",
                triggered_by=triggered_by, is_demo=prospect.is_demo,
            )
            db.add(rec)
            records.append(rec)
        except ProviderError as exc:
            db.add(CRMSyncRecord(
                organization_id=org_id, prospect_id=prospect.id, object_type="association", operation="associate",
                status="failed", provider=hs.provider_label, error_message=exc.message,
                triggered_by=triggered_by, is_demo=prospect.is_demo,
            ))

    # 4. Deal creation (optional)
    if contact_ok and create_deal:
        deal_name = f"{company.name if company else contact.full_name} — HRTech Expansion"
        amt = deal_amount or (24000.0 if (company and (company.employee_count or 0) < 500) else 58000.0)
        deal_props = {"dealname": deal_name, "dealstage": "qualifiedtobuy", "amount": str(int(amt))}
        try:
            deal_ext_id = hs.create_deal(deal_props, contact_ext_id, company_ext_id)
            deal = Deal(
                organization_id=org_id, prospect_id=prospect.id, company_id=company.id if company else None,
                name=deal_name, stage="qualifiedtobuy", amount=amt, external_id=deal_ext_id,
                provider=hs.provider_label, is_demo=prospect.is_demo,
            )
            db.add(deal)
            rec = CRMSyncRecord(
                organization_id=org_id, prospect_id=prospect.id, company_id=company.id if company else None,
                object_type="deal", operation="create", status="success", provider=hs.provider_label,
                external_id=deal_ext_id, request_payload=deal_props,
                triggered_by=triggered_by, is_demo=prospect.is_demo,
            )
            db.add(rec)
            records.append(rec)
        except ProviderError as exc:
            db.add(CRMSyncRecord(
                organization_id=org_id, prospect_id=prospect.id, object_type="deal", operation="create",
                status="failed", provider=hs.provider_label, error_message=exc.message,
                triggered_by=triggered_by, is_demo=prospect.is_demo,
            ))

    if contact_ok:
        if not prospect.crm_synced_at:
            prospect.crm_synced_at = utcnow()
        if prospect.status in ("new", "enriched", "qualified"):
            prospect.status = "crm_synced"

    log_activity(
        db, org_id, "crm.synced",
        f"CRM sync ({hs.provider_label}) for {contact.full_name}: {'success' if contact_ok else 'failed'}",
        entity_type="prospect", entity_id=prospect.id, actor_id=actor_id, is_demo=prospect.is_demo,
    )
    db.flush()
    return records
