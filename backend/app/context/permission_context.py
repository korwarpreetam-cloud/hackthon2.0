import uuid
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.context import DocumentAccessPolicy, Project
from backend.app.models.document import Document
from backend.app.context.schemas import ClassificationLabel, AccessContextOutput


class PermissionContextResolver:
    """
    Permission Context Resolver.
    Security-critical gate ensuring organizational context respects access-control rules.
    Never defaults unknown permissions to PUBLIC.
    Prevents unauthorized information leakage.
    """

    def resolve_access_policy(
        self,
        db: Session,
        document: Document,
        caller_auth: Optional[Dict[str, Any]] = None,
        explicit_classification: Optional[ClassificationLabel] = None,
    ) -> DocumentAccessPolicy:
        existing_policy = (
            db.query(DocumentAccessPolicy)
            .filter(DocumentAccessPolicy.document_id == document.id)
            .first()
        )

        if existing_policy:
            return existing_policy

        meta = document.metadata_json or {}
        source_meta = meta.get("source_metadata", {})
        project_id = source_meta.get("project_id")

        # Classification rule: Never default to PUBLIC
        classification = explicit_classification or ClassificationLabel.INTERNAL
        policy_source = "DEFAULT_INTERNAL"
        allowed_projects = [project_id] if project_id else []
        allowed_roles = ["admin", "employee"]
        allowed_departments: List[str] = []
        is_quarantined = False

        # If project is linked, check if project has specific department restriction
        if project_id:
            prj = db.query(Project).filter(
                (Project.project_code == project_id) | (Project.id == project_id)
            ).first()
            if prj and prj.department:
                allowed_departments.append(prj.department)
                policy_source = f"INHERITED_PROJECT_{prj.project_code}"

        # If document title or content indicates confidential or restricted material
        full_text_lower = (document.title + " " + (document.raw_text[:200] if document.raw_text else "")).lower()
        if "confidential" in full_text_lower:
            classification = ClassificationLabel.CONFIDENTIAL
            allowed_roles = ["admin", "lead"]
        elif "restricted" in full_text_lower or "salary" in full_text_lower or "security incident" in full_text_lower:
            classification = ClassificationLabel.RESTRICTED
            allowed_roles = ["admin", "security_officer"]

        new_policy = DocumentAccessPolicy(
            id=str(uuid.uuid4()),
            document_id=document.id,
            classification=classification.value,
            allowed_roles=allowed_roles,
            allowed_departments=allowed_departments,
            allowed_users=[],
            allowed_projects=allowed_projects,
            policy_source=policy_source,
            is_quarantined=is_quarantined,
        )
        db.add(new_policy)
        db.commit()
        db.refresh(new_policy)
        return new_policy

    def check_caller_access(
        self,
        policy: DocumentAccessPolicy,
        caller_auth: Optional[Dict[str, Any]],
    ) -> bool:
        """
        Deterministic permission enforcement unified with PermissionEvaluationEngine.
        Never allows LLMs to grant access.
        """
        from backend.app.security.permission_engine import CLASSIFICATION_LEVELS, ROLE_CLEARANCE_MAP

        if policy.classification == ClassificationLabel.PUBLIC.value and not policy.is_quarantined:
            return True

        if not caller_auth:
            return False

        caller_role = (caller_auth.get("role") or "EMPLOYEE").upper()
        caller_user_id = str(caller_auth.get("sub") or "")
        caller_dept = caller_auth.get("department", "")

        if policy.is_quarantined:
            return caller_role in ["ADMIN", "SYSTEM", "SECURITY_OFFICER"]

        # Explicit user grant
        if policy.allowed_users and caller_user_id in policy.allowed_users:
            return True

        # Classification clearance check using the shared ROLE_CLEARANCE_MAP
        user_clearance = ROLE_CLEARANCE_MAP.get(caller_role, 1)
        req_level = CLASSIFICATION_LEVELS.get((policy.classification or "INTERNAL").upper(), 2)
        if user_clearance < req_level:
            return False

        # Admin / Executive / Service within tenant
        if caller_role in ["ADMIN", "EXECUTIVE", "SYSTEM", "SERVICE"]:
            return True

        # Scoped role whitelist (if explicitly configured on document)
        allowed_roles_upper = [r.upper() for r in (policy.allowed_roles or [])]
        if allowed_roles_upper and caller_role not in allowed_roles_upper:
            if "EMPLOYEE" in allowed_roles_upper and caller_role in ["DEVELOPER", "ENGINEER", "ANALYST"]:
                pass
            else:
                return False

        # Scoped department whitelist (if explicitly configured on document)
        if policy.allowed_departments and caller_dept not in policy.allowed_departments:
            return False

        return True

    def build_access_context_output(
        self,
        policy: DocumentAccessPolicy,
        caller_auth: Optional[Dict[str, Any]],
    ) -> AccessContextOutput:
        has_access = self.check_caller_access(policy, caller_auth)

        return AccessContextOutput(
            document_id=policy.document_id,
            classification=ClassificationLabel(policy.classification),
            allowed_roles=policy.allowed_roles or [],
            allowed_departments=policy.allowed_departments or [],
            allowed_users=policy.allowed_users or [],
            allowed_projects=policy.allowed_projects or [],
            policy_source=policy.policy_source,
            is_quarantined=policy.is_quarantined,
            is_accessible_to_caller=has_access,
            quarantine_reason="Document quarantined for security review" if policy.is_quarantined else None,
        )


permission_resolver = PermissionContextResolver()
