# Provider acceptance checklist

All API routes below use the /api/v1 prefix. Configure provider secrets on the server only. Use one isolated deployment per provider account set. Never add keys to the demo database.

- **Gemini** uses GEMINI_API_KEY and GEMINI_MODEL. Compare the returned quotes against saved documents. Rule-based research and templates remain available without the key. Source matches cannot prove the interpretation.
- **Apollo and Clay** use APOLLO_API_KEY and CLAY_WEBHOOK_URL with optional CLAY_API_KEY. Verify data mapping and cost on one test prospect. Configure CLAY_CALLBACK_SECRET and have the trusted sender sign the exact JSON bytes. POST /webhooks/clay requires company_id and accepts missing industry, employee_count, estimated_revenue, funding_stage and technologies.
- **HubSpot** uses HUBSPOT_ACCESS_TOKEN or HUBSPOT_CLIENT_ID, HUBSPOT_CLIENT_SECRET and HUBSPOT_REFRESH_TOKEN. Verify permissions, field mapping, deal stages and duplicate handling in a sandbox. Reconcile partially completed syncs before retrying.
- **n8n** uses N8N_BASE_URL and N8N_TRIGGER_TOKEN. Import the enrichment template. Bind the trigger Header Auth credential to X-Workflow-Token and the HTTP node to an Authorization header with a valid Bearer token. Provide REVENUE_ENGINE_URL in n8n, arrange token rotation and verify the workflow returns the last enrichment result. Only this workflow routes to n8n. N8N_API_KEY optionally tests connectivity. Custom asynchronous workflows return {"async":true}, then sign POST /automation/callback using N8N_WEBHOOK_SECRET and X-Revenue-Engine-Signature. Supply execution_id, status (succeeded or failed) and output. Only an awaiting_event execution accepts completion.

## Smartlead staging contract

Leave ENABLE_LIVE_OUTBOUND=false until a trusted event relay, suppression behavior, campaign template and controlled test recipient are ready. Configure SMARTLEAD_API_KEY, SMARTLEAD_WEBHOOK_SECRET, a valid COMPANY_POSTAL_ADDRESS and an HTTPS PUBLIC_BASE_URL. Email quality is a syntax and domain check. Verify actual addresses and permission separately.

1. Configure a controlled campaign to use custom_subject and custom_body, including the footer. Confirm suppression in Smartlead and the application. The application creates or uploads leads. An operator handles sequence configuration and campaign activation in Smartlead.
2. The relay must authenticate the upstream event, preserve a stable unique event ID and map the uploaded custom fields to organization_id and draft_id. A raw provider webhook is insufficient. Send the normalized JSON to POST /webhooks/smartlead.

```json
{"organization_id":"<organization UUID>","draft_id":"<draft UUID>","event_id":"<stable ID>","to_email":"recipient@example.com","event_type":"email_sent"}
```

3. For Smartlead and Clay, put the hex HMAC-SHA256 of the exact request bytes in X-Signature using the corresponding secret. Callback secrets must each have at least 32 characters. Other Smartlead event types are email_reply, email_open, email_bounced and lead_unsubscribed.
4. Verify duplicate delivery is harmless, a changed body is rejected and unsubscribing blocks future submissions. A queued upload does not count as sent. A sent event does not establish inbox delivery. Reconcile uncertain or interrupted submissions manually. Confirm opt-outs also stop sequences already running externally.
