from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    organization_name: str = Field(min_length=2, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class OrgSettingsUpdate(BaseModel):
    name: str | None = None
    website: str | None = None
    industry: str | None = None
    product_name: str | None = None
    product_description: str | None = None
    value_proposition: str | None = None
    settings: dict[str, Any] | None = None


class ICPCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    is_active: bool = False
    target_industries: list[str] = Field(default_factory=list)
    company_sizes: list[str] = Field(default_factory=list)
    employee_min: int | None = None
    employee_max: int | None = None
    revenue_min: int | None = None
    revenue_max: int | None = None
    geographies: list[str] = Field(default_factory=list)
    growth_stages: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    job_openings_keywords: list[str] = Field(default_factory=list)
    min_open_roles: int | None = None
    funding_stages: list[str] = Field(default_factory=list)
    decision_maker_roles: list[str] = Field(default_factory=list)
    exclusions: dict[str, Any] = Field(default_factory=dict)
    scoring_weights: dict[str, float] | None = None


class ProspectCreate(BaseModel):
    full_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    job_title: str | None = None
    company: str | None = None
    website: str | None = None
    linkedin_url: str | None = None
    industry: str | None = None
    employee_count: int | None = None
    location: str | None = None


class ProspectUpdate(BaseModel):
    status: str | None = None
    job_title: str | None = None
    email: str | None = None
    linkedin_url: str | None = None


class ApolloSearchRequest(BaseModel):
    titles: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    employee_min: int | None = None
    employee_max: int | None = None
    limit: int = Field(default=15, ge=1, le=50)
    import_results: bool = False


class BulkIdsRequest(BaseModel):
    prospect_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class EnrichmentRunRequest(BaseModel):
    prospect_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    force_refresh: bool = False


class SignalReviewRequest(BaseModel):
    review_status: str = Field(pattern="^(confirmed|rejected|pending)$")


class ScoreCalculateRequest(BaseModel):
    prospect_id: uuid.UUID | None = None
    prospect_ids: list[uuid.UUID] | None = None
    icp_id: uuid.UUID | None = None


class CRMSyncRequest(BaseModel):
    prospect_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    create_deal: bool = False
    deal_amount: float | None = None


class CampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    channel: str = "email"
    icp_profile_id: uuid.UUID | None = None
    value_proposition: str | None = None
    messaging_guidelines: str | None = None
    daily_send_limit: int = Field(default=50, ge=1, le=500)


class OutboundGenerateRequest(BaseModel):
    prospect_id: uuid.UUID
    campaign_id: uuid.UUID | None = None
    step_type: str = Field(default="initial", pattern="^(initial|follow_up_1|follow_up_2|linkedin)$")
    variant: str | None = None


class DraftUpdateRequest(BaseModel):
    subject: str | None = None
    body: str | None = None


class DraftDecisionRequest(BaseModel):
    notes: str | None = None


class SuppressionCreate(BaseModel):
    value: str = Field(min_length=3, max_length=320)
    kind: str = Field(default="email", pattern="^(email|domain)$")
    reason: str = "manual"


class WorkflowTriggerRequest(BaseModel):
    workflow_key: str
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=150)


class ExperimentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    hypothesis: str = Field(min_length=5)
    campaign_id: uuid.UUID | None = None
    control_label: str = "Control"
    treatment_label: str = "Treatment"
    control_description: str | None = None
    treatment_description: str | None = None
    success_metric: str = Field(default="reply_rate", pattern="^(reply_rate|positive_reply_rate|meeting_rate)$")
    confidence_level: float = Field(default=0.95, ge=0.8, le=0.99)
    assign_prospect_ids: list[uuid.UUID] = Field(default_factory=list)


class ExperimentEventSimRequest(BaseModel):
    prospect_id: uuid.UUID
    event_type: str = Field(pattern="^(replied|positive_reply|meeting_booked)$")


def serialize_prospect(p) -> dict:
    return {
        "id": str(p.id),
        "status": p.status,
        "enrichment_status": p.enrichment_status,
        "discovery_source": p.discovery_source,
        "icp_score": p.icp_score,
        "intent_score": p.intent_score,
        "overall_score": p.overall_score,
        "priority": p.priority,
        "ml_probability": p.ml_probability,
        "disqualification_reason": p.disqualification_reason,
        "is_demo": p.is_demo,
        "created_at": p.created_at,
        "enriched_at": p.enriched_at,
        "qualified_at": p.qualified_at,
        "crm_synced_at": p.crm_synced_at,
        "contact": {
            "id": str(p.contact.id),
            "full_name": p.contact.full_name,
            "first_name": p.contact.first_name,
            "last_name": p.contact.last_name,
            "job_title": p.contact.job_title,
            "seniority": p.contact.seniority,
            "email": p.contact.email,
            "email_status": p.contact.email_status,
            "linkedin_url": p.contact.linkedin_url,
            "location": p.contact.location,
            "unsubscribed": p.contact.unsubscribed,
        },
        "company": {
            "id": str(p.company.id),
            "name": p.company.name,
            "domain": p.company.domain,
            "website": p.company.website,
            "industry": p.company.industry,
            "employee_count": p.company.employee_count,
            "estimated_revenue": p.company.estimated_revenue,
            "headquarters": p.company.headquarters,
            "country": p.company.country,
            "technologies": p.company.technologies,
            "funding_stage": p.company.funding_stage,
            "growth_stage": p.company.growth_stage,
            "open_roles": p.company.open_roles,
            "description": p.company.description,
            "enrichment_status": p.company.enrichment_status,
            "enrichment_confidence": p.company.enrichment_confidence,
            "field_sources": p.company.field_sources,
            "is_demo": p.company.is_demo,
        } if p.company else None,
    }
