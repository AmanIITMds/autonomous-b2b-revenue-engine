# Staging and production deployment

Use the root Dockerfile and a fresh PostgreSQL database dedicated to one organization. The Compose file is a localhost demo. Keep demo and live databases separate. Provider credentials apply to every workspace in the process.

1. Build with `docker build -t revenue-engine:rc .`. The root image builds React and serves it under the same origin as the API. The Render blueprint describes an alternative managed rollout with a web service and PostgreSQL. Review pricing and region before provisioning.
2. Set `ENVIRONMENT=production`, a private `DATABASE_URL`, `PUBLIC_BASE_URL` equal to the external HTTPS origin without trailing slash, `CORS_ORIGINS` equal to that origin, `WEBSITE_FETCH_ENABLED=false` and `ENABLE_LIVE_OUTBOUND=false`. Generate a unique JWT_SECRET_KEY with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and store it in the host secret manager. Never commit it. Choose an appropriate ACCESS_TOKEN_EXPIRE_MINUTES, for example 60. Optional Redis must be private. Single-instance mode uses process-local rate counters by default.
3. Take a database backup before upgrades. Start one instance. The container applies Alembic migrations before serving. From its shell, run `python -m scripts.create_owner` once on the empty database. Supply the password at the hidden prompt. A hosting plan with shell or one-off job access is needed for this step. There is no self-service account recovery.
4. Terminate TLS at a trusted proxy. Limit request bodies at the proxy to 6 MiB, with smaller limits for callbacks. Set timeouts and rate limits. Configure trusted forwarded client IPs only for the actual proxy. Omit query strings and bodies from proxy logs because unsubscribe links carry recipient data. Verify HTTPS redirect and headers.
5. Check `/health` for HTTP 200 and healthy status. Verify `/api/v1/access` returns sandbox false, demo login returns 403, and anonymous analytics returns 401. Sign in, refresh a deep route, import a test CSV and export a workbook. Verify the operator can see and alert on failures.
6. Configure providers individually using [the integration checklist](integrations.md). Treat unconfirmed writes as requiring reconciliation. Keep outbound disabled until test results are reviewed.

## Rollback

Disable outbound and pause external workflows first. Reconcile pending submissions against provider history. Revert to the previous immutable image with a compatible database or restore a tested backup to a separate database before switching traffic. Verify access controls and reporting before re-enabling writes. This release changes model serialization. Retrain older pickle-based models before expecting ML predictions. Do not deserialize old artifacts manually.
