from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import Ctx, admin, get_ctx
from app.core.errors import AppError, Conflict
from app.core.ratelimit import limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.demo.seed import DEMO_EMAIL, seed_demo_workspace
from app.models import Organization, OrganizationMember, User
from app.models.mixins import utcnow
from app.schemas import LoginRequest, OrgSettingsUpdate, RegisterRequest
from app.services.activity import audit, audit_ctx
from app.services.automation import ensure_default_workflows
from app.services.icp import create_default_icp

router = APIRouter(tags=["auth"])


def _auth_response(user: User, org: Organization, role: str) -> dict:
    token = create_access_token(user.id, org.id, role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": role},
        "organization": {
            "id": str(org.id), "name": org.name, "slug": org.slug, "website": org.website,
            "industry": org.industry, "product_name": org.product_name,
            "product_description": org.product_description, "value_proposition": org.value_proposition,
            "is_demo": org.is_demo, "settings": org.settings,
        },
    }


@router.post("/auth/register", status_code=201)
@limiter.limit("20/minute")
def register(request: Request, body: RegisterRequest, db: Session = Depends(get_db)):
    if not settings.sandbox:
        raise AppError("Public registration disabled", status_code=403)
    return provision_owner(db, body, request.client.host if request.client else None)


def provision_owner(db: Session, body: RegisterRequest, ip: str | None = None):
    email = body.email.lower()
    if email == DEMO_EMAIL:
        raise Conflict("Reserved address")
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise Conflict("An account with this email already exists")

    base_slug = re.sub(r"[^a-z0-9]+", "-", body.organization_name.lower()).strip("-") or "org"
    if base_slug == "hrpulse-demo":
        raise Conflict("Reserved workspace")
    slug = base_slug
    idx = 1
    while db.execute(select(Organization).where(Organization.slug == slug)).scalar_one_or_none():
        idx += 1
        slug = f"{base_slug}-{idx}"

    user = User(email=email, full_name=body.full_name.strip(), hashed_password=hash_password(body.password), last_login_at=utcnow())
    org = Organization(name=body.organization_name.strip(), slug=slug, settings={"auto_crm_sync": False, "daily_send_limit": 50})
    db.add_all([user, org])
    db.flush()

    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"))
    create_default_icp(db, org.id, active=True)
    ensure_default_workflows(db, org.id)
    audit(db, org_id=org.id, user_id=user.id, action="auth.register", resource="user", resource_id=user.id,
          ip=ip)
    db.commit()
    return _auth_response(user, org, "owner")


@router.post("/auth/login")
@limiter.limit("30/minute")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if not user or not verify_password(body.password, user.hashed_password):
        raise AppError("Invalid email or password", code="invalid_credentials", status_code=401)
    if not user.is_active:
        raise AppError("Account is disabled", code="account_disabled", status_code=403)
    member = db.execute(select(OrganizationMember).where(OrganizationMember.user_id == user.id)).scalars().first()
    if not member:
        raise AppError("User has no organization membership", code="no_org", status_code=403)
    org = db.get(Organization, member.organization_id)
    if org.is_demo and not settings.sandbox:
        raise AppError("Demo disabled", status_code=403)
    user.last_login_at = utcnow()
    audit(db, org_id=org.id, user_id=user.id, action="auth.login", resource="user", resource_id=user.id,
          ip=request.client.host if request.client else None)
    db.commit()
    return _auth_response(user, org, member.role)


@router.post("/auth/demo-login")
@limiter.limit("30/minute")
def demo_login(request: Request, db: Session = Depends(get_db)):
    """One-click demo workspace login. Seeds the demo workspace on first call if empty."""
    if not settings.sandbox:
        raise AppError("Demo disabled", status_code=403)
    seed_demo_workspace(db)
    user = db.execute(select(User).where(User.email == DEMO_EMAIL)).scalar_one()
    member = db.execute(select(OrganizationMember).where(OrganizationMember.user_id == user.id)).scalars().first()
    org = db.get(Organization, member.organization_id)
    return _auth_response(user, org, member.role)


@router.get("/auth/me")
def me(ctx: Ctx = Depends(get_ctx)):
    return {
        "user": {"id": str(ctx.user.id), "email": ctx.user.email, "full_name": ctx.user.full_name, "role": ctx.role},
        "organization": {
            "id": str(ctx.org.id), "name": ctx.org.name, "slug": ctx.org.slug, "website": ctx.org.website,
            "industry": ctx.org.industry, "product_name": ctx.org.product_name,
            "product_description": ctx.org.product_description, "value_proposition": ctx.org.value_proposition,
            "is_demo": ctx.org.is_demo, "settings": ctx.org.settings,
        },
        "environment": settings.environment,
    }


@router.put("/settings")
def update_settings(body: OrgSettingsUpdate, ctx: Ctx = Depends(admin)):
    for field in ("name", "website", "industry", "product_name", "product_description", "value_proposition"):
        val = getattr(body, field)
        if val is not None:
            setattr(ctx.org, field, val)
    if body.settings is not None:
        merged = dict(ctx.org.settings or {})
        limit = body.settings.get("daily_send_limit", 50)
        if type(limit) is not int or not 1 <= limit <= 10000:
            raise AppError("Daily send limit must be between 1 and 10,000")
        merged.update(body.settings)
        ctx.org.settings = merged
    audit_ctx(ctx, "org.settings_updated", "organization", ctx.org_id)
    ctx.db.commit()
    return {"status": "updated", "organization": {"id": str(ctx.org.id), "name": ctx.org.name, "settings": ctx.org.settings}}


@router.post("/demo/seed")
def reseed_demo(ctx: Ctx = Depends(admin)):
    if not settings.sandbox or not ctx.org.is_demo:
        raise AppError("Demo disabled", status_code=403)
    res = seed_demo_workspace(ctx.db)
    return res
