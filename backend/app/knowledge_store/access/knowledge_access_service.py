from typing import List, Optional, Set
from sqlalchemy.orm import Session

from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.knowledge_store.exceptions import KnowledgeSecurityError


CLASSIFICATION_HIERARCHY = {
    "PUBLIC": 1,
    "INTERNAL": 2,
    "CONFIDENTIAL": 3,
    "RESTRICTED": 4,
}


class KnowledgeAccessService:
    """
    Enforces authorization, RBAC, and document quarantine boundaries
    for Knowledge Store ingestion, retrieval, search, and graph traversal.
    """

    def __init__(self, db: Session):
        self.db = db

    def check_document_access(
        self,
        document_id: str,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> None:
        """
        Verifies that caller has access to the underlying source document
        and that the document is not quarantined.
        Raises KnowledgeSecurityError on violation.
        """
        policy = (
            self.db.query(DocumentAccessPolicy)
            .filter(DocumentAccessPolicy.document_id == document_id)
            .first()
        )
        if not policy:
            return

        if policy.is_quarantined:
            if caller_role not in ["ADMIN", "SECURITY_OFFICER", "SYSTEM"]:
                raise KnowledgeSecurityError(
                    f"Access denied: Document {document_id} is quarantined."
                )

        if policy.classification == "RESTRICTED":
            if caller_role not in ["ADMIN", "SYSTEM"] and (
                not caller_user_id or caller_user_id not in (policy.allowed_users or [])
            ):
                raise KnowledgeSecurityError(
                    f"Access denied: Document {document_id} is RESTRICTED."
                )

    def get_allowed_classifications(self, caller_role: str) -> List[str]:
        """Returns list of classification tiers accessible to caller_role."""
        r = (caller_role or "").upper()
        if r in ["ADMIN", "SYSTEM", "SECURITY_OFFICER", "DEVELOPER", "SERVICE"]:
            return ["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]
        elif r in ["MANAGER", "LEAD"]:
            return ["PUBLIC", "INTERNAL", "CONFIDENTIAL"]
        elif r in ["INTERNAL_USER", "EMPLOYEE", "AUTHENTICATED"]:
            return ["PUBLIC", "INTERNAL"]
        return ["PUBLIC"]

    def filter_permitted_records(
        self,
        records: List[KnowledgeRecord],
        caller_role: str = "INTERNAL_USER",
    ) -> List[KnowledgeRecord]:
        """Filters out records whose classification exceeds the caller's clearance."""
        allowed = self.get_allowed_classifications(caller_role)
        return [
            r for r in records
            if r.classification in allowed and (not r.is_quarantined or caller_role in ["ADMIN", "SYSTEM", "SECURITY_OFFICER"])
        ]
