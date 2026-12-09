from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, JSONType
from app.models.mixins import OrgScoped, Timestamps, UUIDPk, utcnow


class EnrichmentRecord(UUIDPk, OrgScoped, Base):
    __tablename__ = "enrichment_records"
    prospect_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|enriched|partial|failed
    steps: Mapped[list] = mapped_column(JSONType, default=list)  # [{provider, status, fields, duration_ms, cost_usd, error, attempts}]
    field_results: Mapped[dict] = mapped_column(JSONType, default=dict)  # field -> {value, provider, confidence}
    missing_fields: Mapped[list] = mapped_column(JSONType, default=list)
    confidence: Mapped[float | None] = mapped_column(Float)
    total_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    cost_is_estimated: Mapped[bool] = mapped_column(Boolean, default=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)
    execution_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AccountResearch(UUIDPk, OrgScoped, Base):
    __tablename__ = "account_research"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|completed|failed
    provider: Mapped[str] = mapped_column(String(40))  # gemini|rule_based
    model: Mapped[str | None] = mapped_column(String(80))
    summary: Mapped[str | None] = mapped_column(Text)
    sources_analyzed: Mapped[list] = mapped_column(JSONType, default=list)
    recommendations: Mapped[list] = mapped_column(JSONType, default=list)
    unknowns: Mapped[list] = mapped_column(JSONType, default=list)
    rejected_claims: Mapped[list] = mapped_column(JSONType, default=list)  # AI claims dropped by evidence validator
    raw_output: Mapped[dict] = mapped_column(JSONType, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BuyingSignal(UUIDPk, OrgScoped, Base):
    __tablename__ = "buying_signals"
    __table_args__ = (Index("ix_signals_org_category", "organization_id", "category"),)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    research_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("account_research.id", ondelete="CASCADE"))
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("source_documents.id", ondelete="SET NULL"))
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(12), default="EVIDENCE")  # EVIDENCE|INFERENCE
    evidence_url: Mapped[str | None] = mapped_column(String(800))
    evidence_excerpt: Mapped[str | None] = mapped_column(Text)
    evidence_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    signal_strength: Mapped[float] = mapped_column(Float, default=0.5)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    recommended_action: Mapped[str | None] = mapped_column(String(300))
    review_status: Mapped[str] = mapped_column(String(15), default="pending")  # pending|confirmed|rejected
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class ScoringModel(UUIDPk, OrgScoped, Base):
    __tablename__ = "scoring_models"
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer, default=1)
    model_type: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="trained")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    training_data_source: Mapped[str] = mapped_column(String(20))  # historical|simulated
    n_train: Mapped[int] = mapped_column(Integer, default=0)
    n_test: Mapped[int] = mapped_column(Integer, default=0)
    feature_names: Mapped[list] = mapped_column(JSONType, default=list)
    metrics: Mapped[dict] = mapped_column(JSONType, default=dict)
    baseline_metrics: Mapped[dict] = mapped_column(JSONType, default=dict)
    calibration: Mapped[dict] = mapped_column(JSONType, default=dict)
    is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    artifact: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LeadScore(UUIDPk, OrgScoped, Base):
    __tablename__ = "lead_scores"
    prospect_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"), index=True)
    icp_profile_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("icp_profiles.id", ondelete="SET NULL"))
    scoring_model_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("scoring_models.id", ondelete="SET NULL"))
    icp_fit: Mapped[float] = mapped_column(Float)
    buying_intent: Mapped[float] = mapped_column(Float)
    company_growth: Mapped[float] = mapped_column(Float)
    technology: Mapped[float] = mapped_column(Float)
    engagement: Mapped[float] = mapped_column(Float)
    total: Mapped[float] = mapped_column(Float)
    priority: Mapped[str] = mapped_column(String(20))
    weights: Mapped[dict] = mapped_column(JSONType, default=dict)
    breakdown: Mapped[dict] = mapped_column(JSONType, default=dict)
    ml_probability: Mapped[float | None] = mapped_column(Float)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
