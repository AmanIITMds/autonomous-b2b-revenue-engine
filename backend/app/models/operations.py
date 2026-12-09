from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, JSONType
from app.models.mixins import OrgScoped, Timestamps, UUIDPk, utcnow


class AutomationWorkflow(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "automation_workflows"
    __table_args__ = (UniqueConstraint("organization_id", "key", name="uq_workflow_key"),)
    key: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    trigger_type: Mapped[str] = mapped_column(String(20), default="manual")  # manual|webhook|schedule|event
    executor: Mapped[str] = mapped_column(String(20), default="internal")  # internal|n8n
    n8n_webhook_path: Mapped[str | None] = mapped_column(String(200))
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    config: Mapped[dict] = mapped_column(JSONType, default=dict)


class AutomationExecution(UUIDPk, OrgScoped, Base):
    __tablename__ = "automation_executions"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_execution_idempotency"),
        Index("ix_exec_org_status", "organization_id", "status"),
    )
    workflow_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("automation_workflows.id", ondelete="SET NULL"), index=True)
    workflow_key: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(15), default="queued")  # queued|running|succeeded|failed|waiting_callback
    executor: Mapped[str] = mapped_column(String(20), default="internal")
    trigger_source: Mapped[str] = mapped_column(String(20), default="manual")  # manual|api|schedule|webhook|retry|seed
    idempotency_key: Mapped[str | None] = mapped_column(String(150))
    input: Mapped[dict] = mapped_column(JSONType, default=dict)
    output: Mapped[dict] = mapped_column(JSONType, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    parent_execution_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("automation_executions.id", ondelete="SET NULL"))
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class Integration(UUIDPk, OrgScoped, Timestamps, Base):
    """Non-secret integration state. Secrets live only in environment variables."""

    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("organization_id", "provider", name="uq_integration_provider"),)
    provider: Mapped[str] = mapped_column(String(30))
    mode: Mapped[str] = mapped_column(String(10), default="mock")  # live|mock
    status: Mapped[str] = mapped_column(String(20), default="not_configured")  # connected|error|not_configured|mock
    config: Mapped[dict] = mapped_column(JSONType, default=dict)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class Experiment(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "experiments"
    name: Mapped[str] = mapped_column(String(200))
    hypothesis: Mapped[str] = mapped_column(Text)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("campaigns.id", ondelete="SET NULL"))
    control_label: Mapped[str] = mapped_column(String(100), default="Control")
    treatment_label: Mapped[str] = mapped_column(String(100), default="Treatment")
    control_description: Mapped[str | None] = mapped_column(Text)
    treatment_description: Mapped[str | None] = mapped_column(Text)
    success_metric: Mapped[str] = mapped_column(String(30), default="reply_rate")  # reply_rate|positive_reply_rate|meeting_rate
    status: Mapped[str] = mapped_column(String(20), default="running")  # draft|running|completed
    confidence_level: Mapped[float] = mapped_column(Float, default=0.95)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class ExperimentAssignment(UUIDPk, Base):
    __tablename__ = "experiment_assignments"
    __table_args__ = (UniqueConstraint("experiment_id", "prospect_id", name="uq_experiment_prospect"),)
    experiment_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    prospect_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("prospects.id", ondelete="CASCADE"))
    variant: Mapped[str] = mapped_column(String(20))  # control|treatment
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExperimentResult(UUIDPk, Base):
    __tablename__ = "experiment_results"
    experiment_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metric: Mapped[str] = mapped_column(String(30))
    control_n: Mapped[int] = mapped_column(Integer)
    control_conversions: Mapped[int] = mapped_column(Integer)
    treatment_n: Mapped[int] = mapped_column(Integer)
    treatment_conversions: Mapped[int] = mapped_column(Integer)
    control_rate: Mapped[float] = mapped_column(Float)
    treatment_rate: Mapped[float] = mapped_column(Float)
    absolute_lift: Mapped[float] = mapped_column(Float)
    relative_lift: Mapped[float | None] = mapped_column(Float)
    ci_low: Mapped[float | None] = mapped_column(Float)
    ci_high: Mapped[float | None] = mapped_column(Float)
    p_value: Mapped[float | None] = mapped_column(Float)
    test_used: Mapped[str] = mapped_column(String(40))
    assumptions_met: Mapped[bool] = mapped_column(Boolean)
    is_significant: Mapped[bool] = mapped_column(Boolean)
    notes: Mapped[str | None] = mapped_column(Text)


class ActivityLog(UUIDPk, OrgScoped, Base):
    __tablename__ = "activity_logs"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(60))
    message: Mapped[str] = mapped_column(String(500))
    details: Mapped[dict] = mapped_column(JSONType, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditLog(UUIDPk, Base):
    __tablename__ = "audit_logs"
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(80))
    resource: Mapped[str] = mapped_column(String(60))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    details: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
