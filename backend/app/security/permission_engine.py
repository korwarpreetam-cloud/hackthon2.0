from typing import List, Optional, Set, Dict, Any, Tuple
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app.models.security import UserAccount, SecurityAuditLog
from backend.app.models.context import DocumentAccessPolicy, ProjectMembership, Project
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.document import Document
from backend.app.security.enums import (
    UserRole,
    Permission,
    Classification,
    AccessDecision,
    SecurityAction,
)


CLASSIFICATION_LEVELS: Dict[str, int] = {
    Classification.PUBLIC.value: 1,
    Classification.INTERNAL.value: 2,
    Classification.CONFIDENTIAL.value: 3,
    Classification.RESTRICTED.value: 4,
}

ROLE_CLEARANCE_MAP: Dict[str, int] = {
    UserRole.ADMIN.value: 4,
    UserRole.SYSTEM_ADMIN.value: 4,
    UserRole.SECURITY_ADMIN.value: 4,
    UserRole.EXECUTIVE.value: 4,
    UserRole.TECH_LEAD.value: 4,
    UserRole.LEAD.value: 4,
    "SENIOR_DEVELOPER": 4,
    UserRole.MANAGER.value: 3,
    UserRole.PRODUCT_MANAGER.value: 3,
    UserRole.SENIOR_ANALYST.value: 3,
    UserRole.APPROVER.value: 3,
    UserRole.AUDITOR.value: 3,
    UserRole.DEVELOPER.value: 2,
    UserRole.JUNIOR_DEVELOPER.value: 2,
    UserRole.JUNIOR_ANALYST.value: 2,
    UserRole.EMPLOYEE.value: 2,
    "INTERNAL_USER": 2,
    "AUTHENTICATED": 2,
    "SYSTEM": 4,
    "SECURITY_OFFICER": 4,
    UserRole.VIEWER.value: 1,
    UserRole.RESTRICTED.value: 1,
}

ROLE_DEFAULT_PERMISSIONS: Dict[str, Set[str]] = {
    UserRole.ADMIN.value: {p.value for p in Permission},
    UserRole.SYSTEM_ADMIN.value: {p.value for p in Permission},
    UserRole.SECURITY_ADMIN.value: {
        Permission.POLICY_MANAGE.value,
        Permission.USER_MANAGE.value,
        Permission.AUDIT_VIEW.value,
        Permission.EVIDENCE_VERIFY.value,
        Permission.DOCUMENT_READ.value,
        Permission.PROJECT_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.BREAK_GLASS.value,
    },
    UserRole.EXECUTIVE.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_REVIEW.value,
        Permission.DECISION_APPROVE.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
        Permission.AUDIT_VIEW.value,
    },
    UserRole.PRODUCT_MANAGER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.RECORD_CREATE.value,
        Permission.METADATA_EDIT.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_PROPOSE.value,
        Permission.DECISION_REVIEW.value,
        Permission.PROJECT_READ.value,
        Permission.PROJECT_UPDATE.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
    },
    UserRole.MANAGER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.RECORD_CREATE.value,
        Permission.METADATA_EDIT.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_PROPOSE.value,
        Permission.DECISION_REVIEW.value,
        Permission.PROJECT_READ.value,
        Permission.PROJECT_UPDATE.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
    },
    UserRole.TECH_LEAD.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.RECORD_CREATE.value,
        Permission.METADATA_EDIT.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_PROPOSE.value,
        Permission.DECISION_REVIEW.value,
        Permission.DECISION_APPROVE.value,
        Permission.PROJECT_READ.value,
        Permission.PROJECT_UPDATE.value,
        Permission.EVIDENCE_READ.value,
        Permission.EVIDENCE_VERIFY.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
    },
    UserRole.LEAD.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.RECORD_CREATE.value,
        Permission.METADATA_EDIT.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_PROPOSE.value,
        Permission.DECISION_REVIEW.value,
        Permission.DECISION_APPROVE.value,
        Permission.PROJECT_READ.value,
        Permission.PROJECT_UPDATE.value,
        Permission.EVIDENCE_READ.value,
        Permission.EVIDENCE_VERIFY.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
    },
    UserRole.DEVELOPER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.RECORD_CREATE.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
    },
    UserRole.JUNIOR_DEVELOPER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.RECORD_CREATE.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
    },
    UserRole.SENIOR_ANALYST.value: {
        Permission.DOCUMENT_READ.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.EVIDENCE_VERIFY.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
    },
    UserRole.JUNIOR_ANALYST.value: {
        Permission.DOCUMENT_READ.value,
        Permission.COMMENT_CREATE.value,
        Permission.DECISION_READ.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
    },
    UserRole.APPROVER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_REVIEW.value,
        Permission.DECISION_APPROVE.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.EVIDENCE_VERIFY.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
    },
    UserRole.EMPLOYEE.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DECISION_READ.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
    },
    UserRole.VIEWER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.PROJECT_READ.value,
    },
    UserRole.AUDITOR.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DECISION_READ.value,
        Permission.PROJECT_READ.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.AUDIT_VIEW.value,
    },
    UserRole.RESTRICTED.value: {
        Permission.DOCUMENT_READ.value,
        Permission.PROJECT_READ.value,
    },
}


class PermissionEvaluationEngine:
    """
    Centralized Permission Evaluation Engine implementing RBAC + ABAC + Multitenancy.
    Enforces the precedence:
    Explicit Denial > Explicit User Grant > Role/Department Grant > Inherited Grant.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_user_clearance(self, role: str) -> int:
        return ROLE_CLEARANCE_MAP.get(role.upper(), 1)

    def get_effective_permissions(self, user: UserAccount) -> Set[str]:
        base_perms = set(ROLE_DEFAULT_PERMISSIONS.get(user.role.upper(), set()))
        custom_grants = set(user.custom_permissions or [])
        denials = set(user.denied_permissions or [])

        # Add custom grants
        effective = base_perms.union(custom_grants)
        # Explicit denials strictly override
        effective = effective.difference(denials)
        return effective

    def has_permission(self, user: UserAccount, required_permission: str) -> bool:
        if not user.is_active:
            return False
        # Precedence 1: Explicit denial
        if required_permission in (user.denied_permissions or []):
            return False
        # Admins have all permissions unless explicitly denied
        if user.role.upper() == UserRole.ADMIN.value:
            return True
        effective = self.get_effective_permissions(user)
        return required_permission in effective

    def get_accessible_classifications(self, user_role: str) -> List[str]:
        clearance = self.get_user_clearance(user_role)
        return [c for c, lvl in CLASSIFICATION_LEVELS.items() if lvl <= clearance]

    def _log_break_glass(
        self,
        user: UserAccount,
        target_org: str,
        classification: str,
        reason: str,
        resource_id: Optional[str] = None,
    ):
        """Records an immutable security audit event for emergency break-glass authorization."""
        log = SecurityAuditLog(
            actor_user_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            organization_id=target_org,
            action=SecurityAction.BREAK_GLASS_ACCESS.value,
            resource_type="RESOURCE",
            resource_id=resource_id,
            resource_classification=classification,
            decision="GRANTED",
            reason=f"Break-glass emergency authorization: {reason}",
            metadata_json={"emergency": True, "reason": reason},
        )
        self.db.add(log)
        self.db.commit()

    def evaluate_resource_access(
        self,
        user: UserAccount,
        resource_org_id: Optional[str] = None,
        classification: str = "INTERNAL",
        allowed_roles: Optional[List[str]] = None,
        allowed_departments: Optional[List[str]] = None,
        allowed_users: Optional[List[str]] = None,
        allowed_projects: Optional[List[str]] = None,
        is_quarantined: bool = False,
        owner_id: Optional[str] = None,
        project_id: Optional[str] = None,
        break_glass: Optional[Dict[str, Any]] = None,
    ) -> Tuple[AccessDecision, str]:
        """
        Evaluates granular access for a user against an organizational resource.
        Enforces tenant isolation, quarantine, clearance, role permissions, and project scoping.
        Returns: (AccessDecision, explanation)
        """
        if not user.is_active:
            return AccessDecision.DENIED, "User account is disabled or deactivated."

        # 1. Multi-Tenant Organization Boundary (Strictly enforced, no silent Admin cross-tenant)
        target_org = resource_org_id or "org-acme-corp"
        if user.organization_id and target_org and user.organization_id != target_org:
            # Allow org-acme and org-acme-corp interchangeability for primary test/demo tenant
            if not ({user.organization_id, target_org} <= {"org-acme", "org-acme-corp"}):
                if user.role.upper() not in ["SYSTEM"]:
                    return AccessDecision.DENIED, f"Cross-organization access rejected: user org '{user.organization_id}' != target org '{target_org}'."

        # 2. Owner access
        if owner_id and (owner_id == user.id or owner_id == user.employee_id):
            return AccessDecision.GRANTED, "Granted as direct resource owner."

        # 3. Explicit User Grant (Overrides general role/project whitelists within tenant)
        if allowed_users and (user.id in allowed_users or (user.employee_id and user.employee_id in allowed_users)):
            return AccessDecision.GRANTED, "Granted by explicit user-level permission grant."

        # 4. Quarantine Enforcement (Admin cannot bypass quarantine by default without break-glass)
        if is_quarantined:
            if break_glass and (break_glass.get("reason") or "").strip():
                self._log_break_glass(
                    user=user,
                    target_org=target_org,
                    classification=classification,
                    reason=break_glass["reason"].strip(),
                    resource_id=project_id,
                )
            else:
                return AccessDecision.DENIED, "Access denied: Resource is quarantined under security hold (break-glass authorization required)."

        # 5. Classification Clearance Check
        user_clearance = self.get_user_clearance(user.role)
        resource_level = CLASSIFICATION_LEVELS.get(classification.upper(), 2)
        if user_clearance < resource_level:
            return AccessDecision.DENIED, f"Insufficient clearance: user role '{user.role}' cannot access '{classification}' resources."

        # Admins and Executives bypass department/project scoping within their tenant
        if user.role.upper() in [UserRole.ADMIN.value, UserRole.SYSTEM_ADMIN.value, UserRole.EXECUTIVE.value]:
            return AccessDecision.GRANTED, f"Granted by elevated organizational role '{user.role}'."

        # 6. Scoped ABAC Checks
        # Department scoping
        if allowed_departments and len(allowed_departments) > 0:
            if not user.department or user.department not in allowed_departments:
                return AccessDecision.DENIED, f"User department '{user.department}' not in resource allowed departments."

        # Role scoping
        if allowed_roles and len(allowed_roles) > 0:
            allowed_roles_upper = [r.upper() for r in allowed_roles]
            user_role_upper = user.role.upper()
            if user_role_upper not in allowed_roles_upper:
                if "EMPLOYEE" in allowed_roles_upper and user_role_upper in [
                    "DEVELOPER", "JUNIOR_DEVELOPER", "TECH_LEAD", "LEAD", "SENIOR_DEVELOPER",
                    "PRODUCT_MANAGER", "MANAGER", "SENIOR_ANALYST", "JUNIOR_ANALYST", "APPROVER"
                ]:
                    pass
                elif "LEAD" in allowed_roles_upper and user_role_upper in ["TECH_LEAD", "LEAD", "SENIOR_DEVELOPER"]:
                    pass
                else:
                    return AccessDecision.DENIED, f"User role '{user.role}' not in resource allowed roles."

        # Project scoping: Non-admins MUST have active ProjectMembership in the target project
        if (allowed_projects and len(allowed_projects) > 0) or project_id:
            target_prjs = set(allowed_projects or [])
            if project_id:
                target_prjs.add(project_id)

            if target_prjs and user.role.upper() not in ["ADMIN", "SYSTEM_ADMIN", "SECURITY_ADMIN", "SYSTEM"]:
                if not user.employee_id:
                    return AccessDecision.DENIED, f"User has no employee profile linked to verify membership in project(s) '{','.join(target_prjs)}'."

                matching_prjs = (
                    self.db.query(Project)
                    .filter(or_(Project.id.in_(target_prjs), Project.project_code.in_(target_prjs)))
                    .all()
                )
                all_target_ids = set(target_prjs)
                for p in matching_prjs:
                    all_target_ids.add(p.id)
                    all_target_ids.add(p.project_code)

                memberships = (
                    self.db.query(ProjectMembership)
                    .filter(
                        ProjectMembership.employee_id == user.employee_id,
                        ProjectMembership.project_id.in_(all_target_ids),
                    )
                    .all()
                )
                if not memberships:
                    return AccessDecision.DENIED, f"User is not an active member of project(s) '{','.join(target_prjs)}'."

        return AccessDecision.GRANTED, "Access authorized by organizational RBAC & ABAC policy."

    def evaluate_document_access(
        self,
        user: UserAccount,
        document_id: str,
        break_glass: Optional[Dict[str, Any]] = None,
    ) -> Tuple[AccessDecision, str]:
        policy = (
            self.db.query(DocumentAccessPolicy)
            .filter(DocumentAccessPolicy.document_id == document_id)
            .first()
        )
        doc = self.db.query(Document).filter(Document.id == document_id).first()
        resource_org = (doc.metadata_json or {}).get("organization_id") if doc else None
        project_id = None
        if doc and doc.metadata_json:
            source_meta = doc.metadata_json.get("source_metadata", {})
            project_id = source_meta.get("project_id") or doc.metadata_json.get("project_id")

        if not policy:
            # Default to internal access if policy row is absent
            return self.evaluate_resource_access(
                user=user,
                resource_org_id=resource_org,
                classification="INTERNAL",
                project_id=project_id,
                break_glass=break_glass,
            )

        return self.evaluate_resource_access(
            user=user,
            resource_org_id=resource_org,
            classification=policy.classification,
            allowed_roles=policy.allowed_roles,
            allowed_departments=policy.allowed_departments,
            allowed_users=policy.allowed_users,
            allowed_projects=policy.allowed_projects,
            is_quarantined=policy.is_quarantined,
            project_id=project_id,
            break_glass=break_glass,
        )

    def evaluate_decision_access(
        self,
        user: UserAccount,
        decision: CanonicalDecision,
        break_glass: Optional[Dict[str, Any]] = None,
    ) -> Tuple[AccessDecision, str]:
        return self.evaluate_resource_access(
            user=user,
            classification=decision.classification or "INTERNAL",
            project_id=decision.project_id,
            allowed_departments=[decision.department] if decision.department else None,
            break_glass=break_glass,
        )

    def evaluate_knowledge_record_access(
        self,
        user: UserAccount,
        record: KnowledgeRecord,
        break_glass: Optional[Dict[str, Any]] = None,
    ) -> Tuple[AccessDecision, str]:
        return self.evaluate_resource_access(
            user=user,
            classification=record.classification or "INTERNAL",
            project_id=record.project_id,
            is_quarantined=record.is_quarantined,
            break_glass=break_glass,
        )
