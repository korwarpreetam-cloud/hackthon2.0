from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_

from backend.app.models.security import SecurityAuditLog, UserAccount
from backend.app.security.enums import SecurityAction, AccessDecision, Permission


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SecurityAuditService:
    """
    Centralized Security Audit Service.
    Maintains an immutable, queryable audit trail of access decisions,
    authentication events, administrative modifications, and security exceptions.
    """

    def __init__(self, db: Session):
        self.db = db

    def log_event(
        self,
        actor: Optional[UserAccount],
        action: SecurityAction,
        resource_type: str,
        resource_id: Optional[str] = None,
        resource_classification: str = "INTERNAL",
        decision: AccessDecision = AccessDecision.GRANTED,
        reason: Optional[str] = None,
        ip_address: Optional[str] = None,
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> SecurityAuditLog:
        actor_id = actor.id if actor else "anonymous"
        actor_user = actor.username if actor else "anonymous"
        actor_role = actor.role if actor else "UNAUTHENTICATED"
        org_id = actor.organization_id if actor else "org-acme"

        log_entry = SecurityAuditLog(
            actor_user_id=actor_id,
            actor_username=actor_user,
            actor_role=actor_role,
            organization_id=org_id,
            action=action.value if hasattr(action, "value") else str(action),
            resource_type=resource_type,
            resource_id=resource_id,
            resource_classification=resource_classification,
            decision=decision.value if hasattr(decision, "value") else str(decision),
            reason=reason,
            ip_address=ip_address,
            metadata_json=metadata_json or {},
            created_at=utc_now(),
        )

        self.db.add(log_entry)
        self.db.commit()
        self.db.refresh(log_entry)
        return log_entry

    def query_logs(
        self,
        organization_id: str = "org-acme",
        actor_user_id: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        decision: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[SecurityAuditLog]:
        filters = [SecurityAuditLog.organization_id == organization_id]
        if actor_user_id:
            filters.append(SecurityAuditLog.actor_user_id == actor_user_id)
        if action:
            filters.append(SecurityAuditLog.action == action)
        if resource_type:
            filters.append(SecurityAuditLog.resource_type == resource_type)
        if decision:
            filters.append(SecurityAuditLog.decision == decision)

        return (
            self.db.query(SecurityAuditLog)
            .filter(and_(*filters))
            .order_by(SecurityAuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
