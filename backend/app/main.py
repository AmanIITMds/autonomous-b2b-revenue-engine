from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text

from app.api.v1 import (
    analytics, auth, automation, crm, enrichment, icp, integrations, outbound, prospects, research, scoring,
)
from app.core.cache import cache
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, new_request_id, request_id_ctx
from app.core.ratelimit import limiter

configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.validate_production()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI-Powered GTM Intelligence, Automation and Revenue Operations Platform",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or new_request_id()
    token = request_id_ctx.set(rid)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        request_id_ctx.reset(token)


@app.get("/health", tags=["system"])
def health():
    db_ok = False
    db_detail = "ok"
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:  # noqa: BLE001
        db_detail = type(exc).__name__

    redis_h = cache.health()
    overall = "healthy" if db_ok else "unhealthy"
    return {
        "status": overall,
        "environment": settings.environment,
        "services": {
            "database": {"status": "ok" if db_ok else "down", "dialect": "postgresql" if settings.is_postgres else "sqlite", "detail": db_detail},
            "redis": redis_h,
        },
        "integrations_configured": {
            p: settings.provider_configured(p) for p in ("gemini", "hubspot", "apollo", "clay", "smartlead", "n8n")
        },
    }


for r in (
    auth.router, icp.router, prospects.router, enrichment.router, research.router,
    scoring.router, crm.router, outbound.router, analytics.router, automation.router, integrations.router,
):
    app.include_router(r, prefix=settings.api_prefix)
