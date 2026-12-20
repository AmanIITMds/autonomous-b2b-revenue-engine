from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select, text

from app.core.cache import cache
from app.core.config import settings
from app.core.deps import Ctx, get_ctx, writer
from app.integrations.apollo.client import get_apollo
from app.integrations.base import ConnectionTestResult, ProviderError
from app.integrations.clay.client import get_clay
from app.integrations.gemini.client import gemini
from app.integrations.hubspot.client import get_hubspot
from app.integrations.n8n.client import n8n_client
from app.integrations.smartlead.client import get_smartlead
from app.models import Integration
from app.models.mixins import utcnow

router = APIRouter(prefix="/integrations", tags=["integrations"])

CATALOG = [
    ("gemini", "Google Gemini AI", "Structured JSON account research, buying-signal extraction & personalized outbound.", ["GEMINI_API_KEY"]),
    ("hubspot", "HubSpot CRM", "Contact, company, association & deal synchronization.", ["HUBSPOT_ACCESS_TOKEN (or OAuth credentials)"]),
    ("apollo", "Apollo.io", "B2B prospect search & company/contact enrichment.", ["APOLLO_API_KEY"]),
    ("clay", "Clay", "Webhook-driven table enrichment waterfall.", ["CLAY_WEBHOOK_URL", "CLAY_API_KEY"]),
    ("smartlead", "Smartlead", "Outbound campaign creation, lead upload & reply webhooks.", ["SMARTLEAD_API_KEY"]),
    ("n8n", "n8n Automation", "External workflow orchestration via signed webhooks.", ["N8N_BASE_URL", "N8N_API_KEY", "N8N_WEBHOOK_SECRET"]),
    ("postgresql", "PostgreSQL", "Primary relational database for leads, scoring, CRM & revenue analytics.", ["DATABASE_URL"]),
    ("redis", "Redis", "Caching, distributed locks & rate-limit coordination.", ["REDIS_URL"]),
]


@router.get("")
def list_integrations(ctx: Ctx = Depends(get_ctx)):
    saved = {
        i.provider: i for i in ctx.db.execute(select(Integration).where(Integration.organization_id == ctx.org_id)).scalars()
    }
    items = []
    for key, name, desc, env_vars in CATALOG:
        configured = settings.provider_configured(key)
        row = saved.get(key)
        if key in ("postgresql", "redis"):
            mode = "live" if configured else "local"
            status = "connected" if configured else ("fallback" if key == "redis" else "sqlite_dev")
        else:
            mode = "live" if configured else "mock"
            status = (row.status if row and configured else ("mock" if not configured else "configured"))
            if not settings.sandbox and not configured:
                mode = status = "disabled"
        items.append({
            "provider": key,
            "name": name,
            "description": desc,
            "configured": configured,
            "mode": mode,
            "status": status,
            "required_env_vars": env_vars,
            "last_tested_at": row.last_tested_at if row else None,
            "last_success_at": row.last_success_at if row else None,
            "last_error": row.last_error if row else None,
        })
    return {"items": items}


@router.post("/{provider}/test")
def test_integration(provider: str, ctx: Ctx = Depends(writer)):
    res: ConnectionTestResult
    err_msg: str | None = None
    try:
        if provider == "gemini":
            res = gemini.test_connection()
        elif provider == "hubspot":
            res = get_hubspot().test_connection()
        elif provider == "apollo":
            res = get_apollo().test_connection()
        elif provider == "clay":
            res = get_clay().test_connection()
        elif provider == "smartlead":
            res = get_smartlead().test_connection()
        elif provider == "n8n":
            res = n8n_client.test_connection()
        elif provider == "postgresql":
            ctx.db.execute(text("SELECT 1"))
            res = ConnectionTestResult("postgresql", True, "live" if settings.is_postgres else "sqlite_dev",
                                       "PostgreSQL connected" if settings.is_postgres else "Running on local SQLite dev DB (set DATABASE_URL for PostgreSQL)")
        elif provider == "redis":
            h = cache.health()
            res = ConnectionTestResult("redis", h["status"] in ("ok", "not_configured"), h["backend"], h.get("detail", "Redis reachable"))
        else:
            return {"provider": provider, "ok": False, "mode": "unknown", "message": "Unknown provider"}
    except ProviderError as exc:
        err_msg = exc.message
        res = ConnectionTestResult(provider, False, "live", exc.message)

    row = ctx.db.execute(select(Integration).where(Integration.organization_id == ctx.org_id, Integration.provider == provider)).scalar_one_or_none()
    if not row:
        row = Integration(organization_id=ctx.org_id, provider=provider)
        ctx.db.add(row)
    row.mode = res.mode
    row.status = "connected" if (res.ok and res.mode == "live") else ("mock" if res.mode == "mock" else "error")
    row.last_tested_at = utcnow()
    if res.ok:
        row.last_success_at = utcnow()
        row.last_error = None
    else:
        row.last_error = err_msg or res.message
    ctx.db.commit()
    return {"provider": res.provider, "ok": res.ok, "mode": res.mode, "message": res.message, "details": res.details}
