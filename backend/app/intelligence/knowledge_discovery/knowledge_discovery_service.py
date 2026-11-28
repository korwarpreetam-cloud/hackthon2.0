from typing import List
from sqlalchemy.orm import Session

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeConflict,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.intelligence.enums import DiscoveryCategory
from backend.app.intelligence.schemas import (
    KnowledgeDiscoveryResponse,
    DiscoveryItemDTO,
)
from backend.app.intelligence.retrieval.knowledge_retrieval_service import KnowledgeRetrievalService


class KnowledgeDiscoveryService:
    """
    Dedicated Knowledge Discovery Engine:
    Identifies hidden connections, knowledge gaps, unresolved approvals,
    and contradictory policies across the Unified Knowledge Store.
    """

    def __init__(self, db: Session):
        self.db = db
        self.retrieval_service = KnowledgeRetrievalService(db)

    def discover_insights(
        self,
        caller_role: str = "INTERNAL_USER",
    ) -> KnowledgeDiscoveryResponse:
        """Scans the Knowledge Store for gaps, conflicts, and discovery patterns."""
        discoveries: List[DiscoveryItemDTO] = []

        # 1. Detect Unresolved Conflicts / Contradictions
        conflicts = (
            self.db.query(KnowledgeConflict)
            .filter(KnowledgeConflict.is_genuine_contradiction == True)
            .all()
        )
        for conf in conflicts:
            discoveries.append(
                DiscoveryItemDTO(
                    category=DiscoveryCategory.CONTRADICTORY_POLICY,
                    title=f"Contradiction in {conf.conflict_category}",
                    description=f"Direct factual conflict between records {conf.primary_record_id} and {conf.conflicting_record_id}.",
                    related_record_ids=[conf.primary_record_id, conf.conflicting_record_id],
                    confidence=1.0,
                    suggested_action="Route to human review queue or stakeholders for resolution.",
                )
            )

        # 2. Detect Decisions with Unverified Approver Authority or Cycles
        decisions = self.db.query(KnowledgeDecision).all()
        for dec in decisions:
            if dec.authority_status != "APPROVER_AUTHORITY_VERIFIED" and dec.stated_status == "APPROVED_AS_STATED":
                discoveries.append(
                    DiscoveryItemDTO(
                        category=DiscoveryCategory.UNRESOLVED_DECISION,
                        title=f"Unverified Authority for Decision {dec.canonical_decision_id}",
                        description=f"Decision stated as approved but approver '{dec.approver_canonical_id}' authority is unverified against organizational policies.",
                        related_record_ids=[dec.knowledge_record_id],
                        confidence=0.9,
                        suggested_action="Review organizational authority delegation policy for approver.",
                    )
                )
            if dec.cycle_detected:
                discoveries.append(
                    DiscoveryItemDTO(
                        category=DiscoveryCategory.UNRESOLVED_DECISION,
                        title=f"Circular Supersession Cycle in Decision {dec.canonical_decision_id}",
                        description="Directed cycle detected in decision supersession history chain.",
                        related_record_ids=[dec.knowledge_record_id],
                        confidence=1.0,
                        suggested_action="Break circular dependency by establishing linear supersession authority.",
                    )
                )

        # 3. Detect Claims with Insufficient Evidence
        unverified_claims = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.CLAIM.value,
                KnowledgeRecord.validation_status.in_([
                    KnowledgeValidationStatus.INSUFFICIENT_EVIDENCE.value,
                    KnowledgeValidationStatus.UNVERIFIABLE.value,
                ]),
            )
            .all()
        )
        permitted_claims = self.retrieval_service.access_service.filter_permitted_records(unverified_claims, caller_role=caller_role)
        for c in permitted_claims:
            discoveries.append(
                DiscoveryItemDTO(
                    category=DiscoveryCategory.MISSING_EVIDENCE,
                    title=f"Insufficient Evidence for Claim: {c.title[:60]}",
                    description=f"Claim '{c.title}' lacks verified supporting citations in source documents.",
                    related_record_ids=[c.id],
                    confidence=0.85,
                    suggested_action="Ingest source document or policy memo validating this proposition.",
                )
            )

        return KnowledgeDiscoveryResponse(
            discovery_items=discoveries,
            total_discoveries=len(discoveries),
        )
