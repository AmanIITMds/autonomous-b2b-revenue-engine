from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models import ActivityLog, AuditLog


def log_activity(db: Session, org_id: uuid.UUID, action: str, message: str, *, entity_type: str = "system",
                 entity_id=None, actor_id: uuid.UUID | None = None, details: dict | None = None, is_demo: bool = False) -> None:
    db.add(ActivityLog(organization_id=org_id, actor_id=actor_id, entity_type=entity_type,
                       entity_id=str(entity_id) if entity_id else None, action=action, message=message[:500],
                       details=details or {}, is_demo=is_demo))


def audit(db: Session, *, org_id, user_id, action: str, resource: str, resource_id=None, ip=None, user_agent=None,
          details: dict | None = None) -> None:
    db.add(AuditLog(organization_id=org_id, user_id=user_id, action=action, resource=resource,
                    resource_id=str(resource_id) if resource_id else None, ip_address=ip, user_agent=user_agent,
                    details=details or {}))


def audit_ctx(ctx, action: str, resource: str, resource_id=None, details: dict | None = None) -> None:
    audit(ctx.db, org_id=ctx.org_id, user_id=ctx.user.id, action=action, resource=resource, resource_id=resource_id,
          ip=ctx.ip, user_agent=ctx.user_agent, details=details)
