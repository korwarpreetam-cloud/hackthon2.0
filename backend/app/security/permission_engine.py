from typing import List, Optional, Set, Dict, Any, Tuple
from sqlalchemy.orm import Session

from backend.app.models.security import UserAccount
from backend.app.models.context import DocumentAccessPolicy, ProjectMembership
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.document import Document
from backend.app.security.enums import (
    UserRole,
    Permission,
    Classification,
    AccessDecision,
)


CLASSIFICATION_LEVELS: Dict[str, int] = {
    Classification.PUBLIC.value: 1,
    Classification.INTERNAL.value: 2,
    Classification.CONFIDENTIAL.value: 3,
    Classification.RESTRICTED.value: 4,
}

ROLE_CLEARANCE_MAP: Dict[str, int] = {
    UserRole.ADMIN.value: 4,
    UserRole.EXECUTIVE.value: 4,
    "DEVELOPER": 4,
    "SYSTEM": 4,
    "SECURITY_OFFICER": 4,
    UserRole.MANAGER.value: 3,
    UserRole.LEAD.value: 3,
    UserRole.AUDITOR.value: 3,
    UserRole.EMPLOYEE.value: 2,
    "INTERNAL_USER": 2,
    "AUTHENTICATED": 2,
    UserRole.RESTRICTED.value: 1,
    "VIEWER": 1,
}

ROLE_DEFAULT_PERMISSIONS: Dict[str, Set[str]] = {
    UserRole.ADMIN.value: {p.value for p in Permission},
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
    UserRole.MANAGER.value: {
        Permission.DOCUMENT_READ.value,
        Permission.DOCUMENT_WRITE.value,
        Permission.DECISION_READ.value,
        Permission.DECISION_REVIEW.value,
        Permission.PROJECT_READ.value,
        Permission.PROJECT_UPDATE.value,
        Permission.EVIDENCE_READ.value,
        Permission.GRAPH_READ.value,
        Permission.HISTORY_READ.value,
        Permission.CHAT_ACCESS.value,
        Permission.EXPORT_DATA.value,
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
    ) -> Tuple[AccessDecision, str]:
        """
        Evaluates granular access for a user against an organizational resource.
        Returns: (AccessDecision, explanation)
        """
        if not user.is_active:
            return AccessDecision.DENIED, "User account is disabled or deactivated."

        # 1. Multi-Tenant Organization Boundary
        target_org = resource_org_id or user.organization_id or "org-acme-corp"
        if user.organization_id and target_org and user.organization_id != target_org:
            # Allow org-acme and org-acme-corp interchangeability for primary test/demo tenant
            if not ({user.organization_id, target_org} <= {"org-acme", "org-acme-corp"}):
                if user.role.upper() not in ["SYSTEM"]:
                    return AccessDecision.DENIED, f"Cross-organization access rejected: user org '{user.organization_id}' != target org '{target_org}'."

        # 2. Owner access
        if owner_id and (owner_id == user.id or owner_id == user.employee_id):
            return AccessDecision.GRANTED, "Granted as direct resource owner."

        # 3. Explicit User Grant
        if allowed_users and (user.id in allowed_users or (user.employee_id and user.employee_id in allowed_users)):
            return AccessDecision.GRANTED, "Granted by explicit user-level permission grant."

        # 4. Quarantine Enforcement
        if is_quarantined and user.role.upper() not in ["ADMIN", "SYSTEM", "SECURITY_OFFICER"]:
            return AccessDecision.DENIED, "Access denied: Resource is quarantined under security hold."

        # 5. Classification Clearance Check
        user_clearance = self.get_user_clearance(user.role)
        resource_level = CLASSIFICATION_LEVELS.get(classification.upper(), 2)
        if user_clearance < resource_level:
            return AccessDecision.DENIED, f"Insufficient clearance: user role '{user.role}' cannot access '{classification}' resources."

        # Admins and Executives bypass department/project scoping within their tenant
        if user.role.upper() in [UserRole.ADMIN.value, UserRole.EXECUTIVE.value]:
            return AccessDecision.GRANTED, f"Granted by elevated organizational role '{user.role}'."

        # 6. Scoped ABAC Checks
        # Department scoping
        if allowed_departments and len(allowed_departments) > 0:
            if not user.department or user.department not in allowed_departments:
                return AccessDecision.DENIED, f"User department '{user.department}' not in resource allowed departments."

        # Role scoping
        if allowed_roles and len(allowed_roles) > 0:
            if user.role.upper() not in [r.upper() for r in allowed_roles]:
                return AccessDecision.DENIED, f"User role '{user.role}' not in resource allowed roles."

        # Project scoping
        if (allowed_projects and len(allowed_projects) > 0) or project_id:
            target_prjs = set(allowed_projects or [])
            if project_id:
                target_prjs.add(project_id)

            if target_prjs and user.employee_id:
                # Check user's project memberships
                memberships = (
                    self.db.query(ProjectMembership)
                    .filter(
                        ProjectMembership.employee_id == user.employee_id,
                        ProjectMembership.project_id.in_(target_prjs),
                    )
                    .all()
                )
                if not memberships and user.role.upper() not in ["ADMIN", "EXECUTIVE"]:
                    return AccessDecision.DENIED, f"User is not a member of project(s) '{','.join(target_prjs)}'."

        return AccessDecision.GRANTED, "Access authorized by organizational RBAC & ABAC policy."

    def evaluate_document_access(self, user: UserAccount, document_id: str) -> Tuple[AccessDecision, str]:
        policy = (
            self.db.query(DocumentAccessPolicy)
            .filter(DocumentAccessPolicy.document_id == document_id)
            .first()
        )
        if not policy:
            # Default to internal access if policy row is absent
            return self.evaluate_resource_access(user=user, classification="INTERNAL")

        return self.evaluate_resource_access(
            user=user,
            classification=policy.classification,
            allowed_roles=policy.allowed_roles,
            allowed_departments=policy.allowed_departments,
            allowed_users=policy.allowed_users,
            allowed_projects=policy.allowed_projects,
            is_quarantined=policy.is_quarantined,
        )

    def evaluate_decision_access(self, user: UserAccount, decision: CanonicalDecision) -> Tuple[AccessDecision, str]:
        return self.evaluate_resource_access(
            user=user,
            classification=decision.classification or "INTERNAL",
            project_id=decision.project_id,
            allowed_departments=[decision.department] if decision.department else None,
        )

    def evaluate_knowledge_record_access(self, user: UserAccount, record: KnowledgeRecord) -> Tuple[AccessDecision, str]:
        return self.evaluate_resource_access(
            user=user,
            classification=record.classification or "INTERNAL",
            project_id=record.project_id,
            is_quarantined=record.is_quarantined,
        )
