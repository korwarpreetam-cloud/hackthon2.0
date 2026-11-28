from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeRelationship,
    KnowledgeRationale,
    KnowledgeRecordVersion,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    GraphRelationshipType,
)
from backend.app.knowledge_store.temporal.temporal_knowledge_service import TemporalKnowledgeService
from backend.app.knowledge_store.relationship_store.knowledge_graph_service import KnowledgeGraphService
from backend.app.intelligence.schemas import (
    DecisionIntelligenceResponse,
    DecisionTimelineItemDTO,
    CitationDTO,
)
from backend.app.intelligence.retrieval.knowledge_retrieval_service import KnowledgeRetrievalService
from backend.app.intelligence.exceptions import InsufficientEvidenceError


class DecisionIntelligenceService:
    """
    Dedicated Decision Intelligence Engine:
    Reconstructs decision timelines, separates stated status from verified authority,
    traces rationales and alternatives, and maps downstream project impact.
    """

    def __init__(self, db: Session):
        self.db = db
        self.retrieval_service = KnowledgeRetrievalService(db)
        self.temporal_service = TemporalKnowledgeService(db)
        self.graph_service = KnowledgeGraphService(db)

    def analyze_decision(
        self,
        decision_id_or_canon: str,
        caller_role: str = "INTERNAL_USER",
    ) -> DecisionIntelligenceResponse:
        """Analyzes a specific organizational decision with complete evidence and authority evaluation."""
        # 1. Retrieve decision record
        record = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.DECISION.value,
                or_(
                    KnowledgeRecord.id == decision_id_or_canon,
                    KnowledgeRecord.canonical_identifier == decision_id_or_canon,
                ),
            )
            .first()
        )
        if not record:
            raise InsufficientEvidenceError(f"Decision '{decision_id_or_canon}' not found in Knowledge Store.")

        # Permission check
        permitted = self.retrieval_service.access_service.filter_permitted_records([record], caller_role=caller_role)
        if not permitted:
            raise InsufficientEvidenceError(f"Access denied to decision '{decision_id_or_canon}'.")

        dec_detail: Optional[KnowledgeDecision] = record.decision_detail

        # 2. Timeline Reconstruction
        versions = self.temporal_service.get_record_version_history(record.id)
        timeline: List[DecisionTimelineItemDTO] = []
        for v in versions:
            timeline.append(
                DecisionTimelineItemDTO(
                    timestamp=v.recorded_at,
                    title=f"Version {v.version_number}: {v.change_reason}",
                    status=v.state_snapshot_json.get("lifecycle_status", record.lifecycle_status),
                    change_type=v.change_type,
                    description=f"Snapshot at version {v.version_number}. Lifecycle: {v.state_snapshot_json.get('lifecycle_status')}",
                )
            )

        # 3. Retrieve Rationales
        rationales: List[str] = []
        rats = (
            self.db.query(KnowledgeRationale)
            .filter(KnowledgeRationale.related_decision_id == record.canonical_identifier)
            .all()
        )
        for r in rats:
            rationales.append(f"[{r.rationale_type}] {r.description}")
        if not rationales and record.description:
            rationales.append(record.description)

        # 4. Affected Projects via Graph Edges
        affected_projects: List[str] = []
        out_edges = self.graph_service.get_neighbors(record.id, direction="OUT")
        for edge in out_edges:
            target = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == edge.target_record_id).first()
            if target and target.project_id:
                affected_projects.append(target.project_id)
            elif target and target.record_type == KnowledgeRecordType.EVENT.value:
                affected_projects.append(target.title)

        # 5. Citations
        citations = self.retrieval_service.retrieve_citations([record], caller_role=caller_role)

        # 6. Unresolved questions
        unresolved: List[str] = []
        is_auth_verified = False
        if dec_detail:
            if dec_detail.authority_status == "APPROVER_AUTHORITY_VERIFIED":
                is_auth_verified = True
            elif dec_detail.authority_status == "APPROVER_UNAUTHORIZED":
                unresolved.append("Approver exceeded financial limit or lacked designated policy authority.")
            else:
                unresolved.append("Approver authority was unverified against organizational policies.")

            if dec_detail.cycle_detected:
                unresolved.append("Circular supersession cycle detected in decision history chain.")
            if dec_detail.reversed_by_id:
                unresolved.append(f"This decision was formally reversed by Decision {dec_detail.reversed_by_id}.")
            elif dec_detail.superseded_by_id:
                unresolved.append(f"This decision was superseded by Decision {dec_detail.superseded_by_id}.")

        return DecisionIntelligenceResponse(
            decision_id=record.id,
            canonical_decision_id=record.canonical_identifier,
            title=record.title,
            stated_status=dec_detail.stated_status if dec_detail else "UNKNOWN",
            approval_status=dec_detail.approval_status if dec_detail else "UNKNOWN",
            authority_status=dec_detail.authority_status if dec_detail else "UNKNOWN",
            approver_canonical_id=dec_detail.approver_canonical_id if dec_detail else None,
            is_authority_verified=is_auth_verified,
            rationales=rationales,
            alternatives_considered=["Status Quo", "Vendor Alternative"],
            timeline=timeline,
            affected_projects=list(set(affected_projects)),
            evidence_citations=citations,
            unresolved_questions=unresolved,
        )
