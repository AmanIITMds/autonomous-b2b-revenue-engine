from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, JSONType
from app.models.mixins import OrgScoped, Timestamps, UUIDPk, utcnow


class Campaign(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "campaigns"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_campaign_name"),)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|active|paused|completed
    channel: Mapped[str] = mapped_column(String(20), default="email")
    icp_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("icp_profiles.id", ondelete="SET NULL"))
    value_proposition: Mapped[str | None] = mapped_column(Text)
    messaging_guidelines: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(30), default="smartlead_simulated")
    external_campaign_id: Mapped[str | None] = mapped_column(String(100))
    daily_send_limit: Mapped[int] = mapped_column(Integer, default=50)
    spend_usd: Mapped[float] = mapped_column(Float, default=0.0)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class EmailTemplate(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "email_templates"
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("campaigns.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(150))
    step_type: Mapped[str] = mapped_column(String(20))  # initial|follow_up_1|follow_up_2|linkedin
    subject_template: Mapped[str | None] = mapped_column(String(300))
    body_template: Mapped[str] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class EmailDraft(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "email_drafts"
    __table_args__ = (Index("ix_drafts_org_status", "organization_id", "status"),)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    prospect_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"), index=True)
    step_type: Mapped[str] = mapped_column(String(20), default="initial")
    variant: Mapped[str | None] = mapped_column(String(20))  # control|treatment for experiments
    subject: Mapped[str | None] = mapped_column(String(300))
    opening: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    value_proposition: Mapped[str | None] = mapped_column(Text)
    call_to_action: Mapped[str | None] = mapped_column(Text)
    personalization_evidence: Mapped[list] = mapped_column(JSONType, default=list)
    generator: Mapped[str] = mapped_column(String(30))  # gemini|template
    status: Mapped[str] = mapped_column(String(20), default="pending_approval")
    # pending_approval|approved|rejected|sent|failed|blocked
    version: Mapped[int] = mapped_column(Integer, default=1)
    version_history: Mapped[list] = mapped_column(JSONType, default=list)
    send_error: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(150))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class EmailApproval(UUIDPk, OrgScoped, Base):
    __tablename__ = "email_approvals"
    draft_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("email_drafts.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(10))  # approved|rejected
    draft_version: Mapped[int] = mapped_column(Integer)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutboundEvent(UUIDPk, OrgScoped, Base):
    __tablename__ = "outbound_events"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider_event_id", name="uq_outbound_provider_event"),
        Index("ix_outbound_org_type", "organization_id", "event_type"),
    )
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    prospect_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"), index=True)
    draft_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("email_drafts.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(30))
    # sent|opened|clicked|replied|positive_reply|negative_reply|bounced|unsubscribed|meeting_booked
    provider: Mapped[str] = mapped_column(String(30))
    provider_event_id: Mapped[str | None] = mapped_column(String(150))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    details: Mapped[dict] = mapped_column(JSONType, default=dict)


class CRMSyncRecord(UUIDPk, OrgScoped, Base):
    __tablename__ = "crm_sync_records"
    __table_args__ = (Index("ix_crm_org_status", "organization_id", "status"),)
    prospect_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"))
    object_type: Mapped[str] = mapped_column(String(20))  # contact|company|deal|association
    operation: Mapped[str] = mapped_column(String(20))  # create|update|associate|skip
    status: Mapped[str] = mapped_column(String(15))  # success|failed|pending
    provider: Mapped[str] = mapped_column(String(30))  # hubspot|hubspot_simulated
    external_id: Mapped[str | None] = mapped_column(String(100))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    error_message: Mapped[str | None] = mapped_column(Text)
    request_payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    response_payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(150), index=True)
    triggered_by: Mapped[str] = mapped_column(String(20), default="manual")  # manual|auto|workflow
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Deal(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "deals"
    prospect_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="SET NULL"))
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(250))
    pipeline: Mapped[str] = mapped_column(String(80), default="default")
    stage: Mapped[str] = mapped_column(String(50))
    amount: Mapped[float | None] = mapped_column(Float)
    external_id: Mapped[str | None] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(30), default="hubspot_simulated")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Opportunity(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "opportunities"
    __table_args__ = (Index("ix_opps_org_stage", "organization_id", "stage"),)
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="SET NULL"))
    prospect_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="SET NULL"), index=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)
    deal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("deals.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(250))
    stage: Mapped[str] = mapped_column(String(30), default="discovery")
    # discovery|demo|proposal|negotiation|closed_won|closed_lost
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str | None] = mapped_column(String(50))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lost_reason: Mapped[str | None] = mapped_column(String(200))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class RevenueEvent(UUIDPk, OrgScoped, Base):
    __tablename__ = "revenue_events"
    opportunity_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("campaigns.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(30))  # pipeline_created|closed_won|closed_lost
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    attribution_model: Mapped[str] = mapped_column(String(30), default="last_touch")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
