from typing import List, Tuple, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.models.security import UserAccount
from backend.app.security.permission_engine import PermissionEvaluationEngine
from backend.app.security.audit_service import SecurityAuditService
from backend.app.security.enums import SecurityAction, AccessDecision, Permission
from backend.app.intelligence.orchestration.context_builder import ContextBuilder


class PermissionAwareContextBuilder:
    """
    Enforces authorization before building LLM prompt context blocks.
    Guarantees that:
    1. Unauthorized records are pruned BEFORE reaching context.
    2. The LLM is NEVER sent confidential information with instructions to ignore it.
    3. Pruned attempts are logged to the security audit trail.
    4. Citations and summaries contain exclusively authorized sources.
    """

    def __init__(self, db: Session):
        self.db = db
        self.permission_engine = PermissionEvaluationEngine(db)
        self.audit_service = SecurityAuditService(db)

    def filter_and_build_context(
        self,
        records: List[KnowledgeRecord],
        user: Optional[UserAccount],
        query_text: str = "",
        max_tokens_budget: int = 4000,
    ) -> Tuple[str, List[str], List[Dict[str, Any]]]:
        """
        Filters candidate records against user permissions, constructs prompt context,
        and logs audit records for any pruned content.
        Returns:
            (sanitized_context_text, authorized_record_ids, authorized_records_metadata)
        """
        if not user:
            return "No authorized organizational knowledge records found for this unauthenticated query.", [], []

        authorized_records: List[KnowledgeRecord] = []
        pruned_records: List[KnowledgeRecord] = []

        for r in records:
            decision, reason = self.permission_engine.evaluate_knowledge_record_access(user, r)
            if decision == AccessDecision.GRANTED:
                authorized_records.append(r)
            else:
                pruned_records.append(r)
                # Log audit trail for security-pruned record
                self.audit_service.log_event(
                    actor=user,
                    action=SecurityAction.AI_CONTEXT_PRUNED,
                    resource_type="KNOWLEDGE_RECORD",
                    resource_id=r.id,
                    resource_classification=r.classification,
                    decision=AccessDecision.DENIED,
                    reason=f"Pruned from AI context: {reason}",
                    metadata_json={"query": query_text, "record_title": r.title},
                )

        if not authorized_records:
            return "No authorized organizational knowledge records found for this query.", [], []

        context_text, included_ids = ContextBuilder.build_context_block(
            authorized_records,
            max_tokens_budget=max_tokens_budget,
        )

        metadata = [
            {
                "id": r.id,
                "title": r.title,
                "record_type": r.record_type,
                "classification": r.classification,
                "project_id": r.project_id,
            }
            for r in authorized_records
        ]

        return context_text, included_ids, metadata
