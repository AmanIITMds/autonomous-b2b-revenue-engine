from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType
from app.models.mixins import OrgScoped, Timestamps, UUIDPk, utcnow


class Company(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("organization_id", "domain", name="uq_company_domain"),
        Index("ix_companies_org_name", "organization_id", "name"),
    )
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    domain: Mapped[str | None] = mapped_column(String(253))
    website: Mapped[str | None] = mapped_column(String(500))
    industry: Mapped[str | None] = mapped_column(String(150))
    employee_count: Mapped[int | None] = mapped_column(Integer)
    estimated_revenue: Mapped[int | None] = mapped_column(BigInteger)  # USD / year
    headquarters: Mapped[str | None] = mapped_column(String(250))
    country: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    technologies: Mapped[list] = mapped_column(JSONType, default=list)
    funding_stage: Mapped[str | None] = mapped_column(String(50))
    growth_stage: Mapped[str | None] = mapped_column(String(50))
    open_roles: Mapped[int | None] = mapped_column(Integer)
    growth_signals: Mapped[list] = mapped_column(JSONType, default=list)
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    enrichment_status: Mapped[str] = mapped_column(String(20), default="pending")
    enrichment_confidence: Mapped[float | None] = mapped_column(Float)
    field_sources: Mapped[dict] = mapped_column(JSONType, default=dict)  # field -> {provider, confidence, at}
    last_researched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    contacts: Mapped[list["Contact"]] = relationship(back_populates="company")


class Contact(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "contacts"
    __table_args__ = (UniqueConstraint("organization_id", "email", name="uq_contact_email"),)
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(220), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(200))
    seniority: Mapped[str | None] = mapped_column(String(50))
    department: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(320))
    email_status: Mapped[str] = mapped_column(String(20), default="unknown")  # valid|risky|invalid|unknown
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(50))
    location: Mapped[str | None] = mapped_column(String(200))
    unsubscribed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    field_sources: Mapped[dict] = mapped_column(JSONType, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    company: Mapped[Company | None] = relationship(back_populates="contacts")


class ImportBatch(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "import_batches"
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # csv|apollo|manual|demo|n8n
    filename: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default="completed")
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    invalid_count: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSONType, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Prospect(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "prospects"
    __table_args__ = (
        UniqueConstraint("organization_id", "contact_id", name="uq_prospect_contact"),
        Index("ix_prospects_org_status", "organization_id", "status"),
        Index("ix_prospects_org_score", "organization_id", "overall_score"),
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    icp_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("icp_profiles.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), default="new", nullable=False)
    enrichment_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    discovery_source: Mapped[str] = mapped_column(String(30), default="manual")
    icp_score: Mapped[float | None] = mapped_column(Float)
    intent_score: Mapped[float | None] = mapped_column(Float)
    overall_score: Mapped[float | None] = mapped_column(Float)
    priority: Mapped[str | None] = mapped_column(String(20))  # high|medium|low|disqualified
    ml_probability: Mapped[float | None] = mapped_column(Float)
    disqualification_reason: Mapped[str | None] = mapped_column(String(300))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Funnel milestones (set once, used for analytics)
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qualified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    crm_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outreach_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    meeting_booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opportunity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(10))  # won|lost

    contact: Mapped[Contact] = relationship(lazy="joined")
    company: Mapped[Company | None] = relationship(lazy="joined")


class ProspectSource(UUIDPk, OrgScoped, Base):
    __tablename__ = "prospect_sources"
    prospect_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"), index=True)
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("import_batches.id", ondelete="SET NULL"))
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_ref: Mapped[str | None] = mapped_column(String(300))
    raw_record: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SourceDocument(UUIDPk, OrgScoped, Base):
    """Stored copy of permitted public content used as research evidence."""

    __tablename__ = "source_documents"
    __table_args__ = (UniqueConstraint("organization_id", "company_id", "url", name="uq_source_doc_url"),)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(800), nullable=False)
    title: Mapped[str | None] = mapped_column(String(400))
    doc_type: Mapped[str] = mapped_column(String(30), default="webpage")  # homepage|careers|press|blog|about
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SuppressionEntry(UUIDPk, OrgScoped, Base):
    __tablename__ = "suppression_list"
    __table_args__ = (UniqueConstraint("organization_id", "value", name="uq_suppression_value"),)
    value: Mapped[str] = mapped_column(String(320), nullable=False)  # email or @domain
    kind: Mapped[str] = mapped_column(String(10), default="email")  # email|domain
    reason: Mapped[str] = mapped_column(String(50), default="manual")  # unsubscribe|bounce|manual|complaint
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
