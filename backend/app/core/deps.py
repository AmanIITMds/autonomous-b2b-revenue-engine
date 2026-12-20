from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Organization, OrganizationMember, User

bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {"viewer": 0, "member": 1, "admin": 2, "owner": 3}


@dataclass
class Ctx:
    user: User
    org: Organization
    role: str
    db: Session
    ip: str | None = None
    user_agent: str | None = None

    @property
    def org_id(self) -> uuid.UUID:
        return self.org.id


def get_ctx(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Ctx:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if not creds or creds.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = decode_access_token(creds.credentials)
        user_id = uuid.UUID(payload["sub"])
        org_id = uuid.UUID(payload["org"])
    except Exception:
        raise unauthorized
    member = db.execute(
        select(OrganizationMember).where(OrganizationMember.user_id == user_id, OrganizationMember.organization_id == org_id)
    ).scalar_one_or_none()
    if not member:
        raise unauthorized
    user = db.get(User, user_id)
    org = db.get(Organization, org_id)
    if not user or not user.is_active or not org or (org.is_demo and not settings.sandbox):
        raise unauthorized
    return Ctx(
        user=user, org=org, role=member.role, db=db,
        ip=request.client.host if request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:300],
    )


def require_role(min_role: str):
    def _dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if ROLE_RANK.get(ctx.role, -1) < ROLE_RANK[min_role]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role '{min_role}' or higher")
        return ctx

    return _dep


writer = require_role("member")
admin = require_role("admin")
