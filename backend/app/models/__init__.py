"""Import every model so Base.metadata is complete (Alembic autogenerate + create_all)."""
from app.models.icp import DEFAULT_WEIGHTS, ICPProfile
from app.models.intelligence import AccountResearch, BuyingSignal, EnrichmentRecord, LeadScore, ScoringModel
from app.models.operations import (
    ActivityLog, AuditLog, AutomationExecution, AutomationWorkflow, Experiment, ExperimentAssignment,
    ExperimentResult, Integration,
)
from app.models.prospects import (
    Company, Contact, ImportBatch, Prospect, ProspectSource, SourceDocument, SuppressionEntry,
)
from app.models.revenue import (
    Campaign, CRMSyncRecord, Deal, EmailApproval, EmailDraft, EmailTemplate, Opportunity, OutboundEvent, RevenueEvent,
)
from app.models.tenancy import Organization, OrganizationMember, User

__all__ = [
    "DEFAULT_WEIGHTS", "ICPProfile", "AccountResearch", "BuyingSignal", "EnrichmentRecord", "LeadScore", "ScoringModel",
    "ActivityLog", "AuditLog", "AutomationExecution", "AutomationWorkflow", "Experiment", "ExperimentAssignment",
    "ExperimentResult", "Integration", "Company", "Contact", "ImportBatch", "Prospect", "ProspectSource",
    "SourceDocument", "SuppressionEntry", "Campaign", "CRMSyncRecord", "Deal", "EmailApproval", "EmailDraft",
    "EmailTemplate", "Opportunity", "OutboundEvent", "RevenueEvent", "Organization", "OrganizationMember", "User",
]
