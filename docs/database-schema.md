# Database Schema

The PostgreSQL schema (managed via Alembic in `backend/alembic/`) contains **33 normalized tables**:

- **Tenancy & Auth:** `users`, `organizations`, `organization_members`, `audit_logs`, `activity_logs`
- **ICP & Discovery:** `icp_profiles`, `companies`, `contacts`, `prospects`, `import_batches`, `prospect_sources`, `source_documents`, `suppression_list`
- **Enrichment & AI Research:** `enrichment_records`, `account_research`, `buying_signals`
- **Scoring & ML:** `lead_scores`, `scoring_models`
- **CRM & Outbound:** `crm_sync_records`, `deals`, `campaigns`, `email_templates`, `email_drafts`, `email_approvals`, `outbound_events`
- **Revenue & Experimentation:** `opportunities`, `revenue_events`, `experiments`, `experiment_assignments`, `experiment_results`
- **Automation & Integrations:** `automation_workflows`, `automation_executions`, `integrations`

All tables use UUID primary keys, foreign keys with appropriate cascade rules, composite indexes on `(organization_id, status/score/created_at)`, and `JSONB` on PostgreSQL for provider metadata.
