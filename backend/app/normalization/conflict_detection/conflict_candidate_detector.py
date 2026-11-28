import uuid
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.normalization import (
    ConflictCandidate,
    NormalizedClaim,
    CanonicalDecision,
    NormalizationReviewQueue,
)
from backend.app.normalization.enums import (
    ConflictCategory,
    ConflictStatus,
)
from backend.app.normalization.schemas import ConflictCandidateRecord, ProvenanceLink
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager


class ConflictCandidateDetector:
    """
    Detects potential contradictions and conflicting assertions across organizational records.
    Crucially: NEVER decides which record is objectively true or authoritative.
    Flags candidates for human review or Layer 5 validation while preserving all versions.
    """

    def __init__(self, db: Session, provenance_mgr: Optional[ProvenanceManager] = None):
        self.db = db
        self.provenance_mgr = provenance_mgr or ProvenanceManager(db)

    def register_value_conflict(
        self,
        primary_claim: NormalizedClaim,
        conflicting_claim: NormalizedClaim,
        document_id: str,
        detection_rationale: Optional[str] = None,
        classification: str = "INTERNAL",
    ) -> ConflictCandidate:
        """
        Registers a conflict when two claims about the same subject and predicate assert different values.
        Distinguishes between genuine factual conflicts and temporal differences.
        """
        # Check if temporal difference
        is_temporal = (
            primary_claim.temporal_anchor is not None
            and conflicting_claim.temporal_anchor is not None
            and primary_claim.temporal_anchor.lower() != conflicting_claim.temporal_anchor.lower()
        )

        category = ConflictCategory.TEMPORAL_DIFFERENCE.value if is_temporal else ConflictCategory.VALUE_CONFLICT.value
        status = ConflictStatus.TEMPORAL_EVOLUTION.value if is_temporal else ConflictStatus.DETECTED.value

        rationale = detection_rationale or (
            f"Claims assert different values for predicate '{primary_claim.predicate}': "
            f"'{primary_claim.object_value}' vs '{conflicting_claim.object_value}'."
        )

        temporal_expl = None
        if is_temporal:
            temporal_expl = f"Anchors differ: '{primary_claim.temporal_anchor}' vs '{conflicting_claim.temporal_anchor}'. Likely temporal evolution."

        docs = list(set(filter(None, [document_id])))
        # Get documents from claims if available
        # Find existing conflict candidate to avoid duplicating
        existing = self.db.query(ConflictCandidate).filter(
            ConflictCandidate.primary_record_id.in_([primary_claim.id, conflicting_claim.id]),
            ConflictCandidate.conflicting_record_id.in_([primary_claim.id, conflicting_claim.id]),
        ).first()

        if existing:
            return existing

        candidate = ConflictCandidate(
            id=f"conflict_{uuid.uuid4().hex[:12]}",
            category=category,
            status=status,
            primary_record_id=primary_claim.id,
            conflicting_record_id=conflicting_claim.id,
            record_type="CLAIM",
            description=f"Conflicting values for {primary_claim.predicate}",
            detection_rationale=rationale,
            temporal_explanation=temporal_expl,
            involved_document_ids=docs,
            confidence_score=0.95,
            classification=classification,
        )
        self.db.add(candidate)
        self.db.flush()

        # Enqueue for review if genuine value conflict
        if not is_temporal:
            self.db.add(NormalizationReviewQueue(
                item_type="CONFLICT",
                item_id=candidate.id,
                reason=rationale,
                status="PENDING",
            ))

        return candidate

    def register_decision_conflict(
        self,
        decision_1: CanonicalDecision,
        decision_2: CanonicalDecision,
        document_id: str,
        detection_rationale: Optional[str] = None,
        classification: str = "INTERNAL",
    ) -> ConflictCandidate:
        """
        Registers a conflict when two decisions on the same topic contradict or reverse each other.
        """
        category = ConflictCategory.STATUS_CONTRADICTION.value
        status = ConflictStatus.DETECTED.value

        rationale = detection_rationale or (
            f"Contradictory decision statuses for '{decision_1.title}': "
            f"'{decision_1.stated_status}' vs '{decision_2.stated_status}'."
        )

        docs = list(set(filter(None, [document_id])))
        candidate = ConflictCandidate(
            id=f"conflict_{uuid.uuid4().hex[:12]}",
            category=category,
            status=status,
            primary_record_id=decision_1.id,
            conflicting_record_id=decision_2.id,
            record_type="DECISION",
            description=f"Status contradiction in decision: {decision_1.title}",
            detection_rationale=rationale,
            involved_document_ids=docs,
            confidence_score=0.90,
            classification=classification,
        )
        self.db.add(candidate)
        self.db.flush()

        self.db.add(NormalizationReviewQueue(
            item_type="CONFLICT",
            item_id=candidate.id,
            reason=rationale,
            status="PENDING",
        ))

        return candidate
