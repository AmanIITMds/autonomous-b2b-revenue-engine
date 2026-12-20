# Release assessment

Base revision b95412cc58f7ab1e39fb26d76052d8c816c998b1. The uploaded source matched the public repository after excluding generated files and line endings.

**Decision** — Ready for a synthetic-data demonstration and a controlled staging trial. Live customer operations still require the acceptance checks below.

## Findings and changes

| Original behavior | Change in this branch |
| --- | --- |
| Production allowed self-registration and one-click access to a shared owner account. | Demo, reseeding and public registration require a credential-free sandbox. Production uses an operator-created owner. Existing demo tokens are rejected. |
| Unconfigured callback secrets allowed writes. Smartlead looked up the first matching email across organizations. | Require signatures. Match Smartlead events to workspace, draft and recipient, then deduplicate event IDs. Only pending n8n jobs accept completion. |
| Some linked IDs were accepted without workspace checks. | Validate campaign, ICP and experiment references. Clear browser query cache between sessions. |
| Changing a recipient kept an approved message ready to send. Parallel sends could race quota checks. | Reset approval on recipient or draft change. Lock workspace and draft rows in PostgreSQL. Reserve quota before a live upload. |
| Upload success immediately counted as delivery activity. | Separate reserved, queued, uncertain and sent states. A signed send event records a send. Inbox delivery remains unknown. |
| Several workflows returned generic success with no work. | Compute real analytics, require target selection and route import, reply handling and approved outreach through dedicated actions. |
| Model loading executed pickle deserialization. Synthetic training was available on ordinary workspaces. | Store numeric JSON trees. Test probability parity. Only demo workspaces can request synthetic fallback through the training endpoint. |
| Separate static deployment had no API proxy. Database failures returned HTTP 200. | One image serves the SPA and API. Health reports 503 on missing schema or configured cache outage. |
| Source retrieval followed redirects. | Direct website fetching stays off in production. Operators can attach permitted source text and an HTTPS reference. |
| Demo databases, dependency folders and logs inflated the handoff. | Distribute tracked sources, lockfiles, migrations, screenshots and tests. |

## Verification performed locally

- 19 pytest cases covering the API, authorization, scoring, callbacks, suppression, uploads, workflow idempotency and exports. Provider requests were simulated.
- Two Vitest tests and a successful TypeScript/Vite build. Two Chromium tests covered desktop navigation and a mobile sign-out journey against the built UI served by FastAPI.
- PostgreSQL migration and Alembic schema comparison, seeded dashboard and production-mode owner provisioning, login, anonymous access rejection and concurrent requests sharing one idempotency key.

## Remaining gates

1. Run CI on a hosted runner, including the Docker image and Compose health checks. The local environment lacked a Docker daemon. Apply the hosting blueprint in a staging account and verify proxy behavior, HTTPS, request limits and application logs.
2. Connect provider sandbox accounts individually. Confirm request shapes, quotas, partial failures, webhook signatures and recipient suppression using controlled addresses. No external account was tested. Direct Smartlead callback payloads require a trusted adapter.
3. Pilot with one organization and one application instance. Move long jobs to a durable queue with recovery and reconciliation before increasing throughput. Check stale running jobs after restarts. Test provider timeouts during CRM writes and campaigns before retrying.
4. Run load tests with expected imports and reports. Several analytics queries load rows into memory. Set latency and error budgets. Prove backup restoration, secret rotation, operator recovery, monitoring and incident response.
5. Review contact provenance, consent, retention, deletion and campaign policy before processing real records. Validate ML on time-separated business outcomes before using predicted probabilities. Demo results establish no business lift.
