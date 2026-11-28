from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session

from backend.app.models.validation import (
    ValidatedClaim,
    ValidatedDecision,
    ValidatedEvent,
    ContradictionAssessment,
    EvidenceVerification,
)


class ValidationAuditService:
    """
    Provides explainability reports and complete audit trails for validation outcomes.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_record_explanation(self, record_id: str) -> Dict[str, Any]:
        # 1. Check ValidatedClaim
        claim = self.db.query(ValidatedClaim).filter(
            (ValidatedClaim.id == record_id) | (ValidatedClaim.normalized_claim_id == record_id)
        ).first()
        if claim:
            return {
                "record_id": claim.normalized_claim_id,
                "record_type": "CLAIM",
                "statement": claim.canonical_claim_text,
                "outcome": claim.validation_outcome,
                "explanation": claim.explanation,
                "confidence_score": claim.confidence_score,
                "temporal_status": claim.temporal_status,
                "supporting_evidence_count": len(claim.supporting_evidence_ids or []),
                "unresolved_reason": claim.unresolved_reason,
            }

        # 2. Check ValidatedDecision
        dec = self.db.query(ValidatedDecision).filter(
            (ValidatedDecision.id == record_id) | (ValidatedDecision.canonical_decision_id == record_id)
        ).first()
        if dec:
            return {
                "record_id": dec.canonical_decision_id,
                "record_type": "DECISION",
                "title": dec.decision_title,
                "stated_status": dec.stated_status,
                "approval_status": dec.approval_status,
                "authority_status": dec.authority_status,
                "approver_id": dec.approver_canonical_id,
                "cycle_detected": dec.cycle_detected,
                "explanation": dec.explanation,
            }

        # 3. Check Contradiction
        conf = self.db.query(ContradictionAssessment).filter(
            (ContradictionAssessment.id == record_id) | (ContradictionAssessment.conflict_candidate_id == record_id)
        ).first()
        if conf:
            return {
                "record_id": conf.conflict_candidate_id,
                "record_type": "CONTRADICTION",
                "conflict_category": conf.conflict_category,
                "outcome": conf.outcome,
                "is_genuine_contradiction": conf.is_genuine_contradiction,
                "temporal_evolution": conf.temporal_evolution_explanation,
                "explanation": conf.explanation,
            }

        return {
            "record_id": record_id,
            "status": "NOT_FOUND",
            "message": f"No validation record found matching identifier {record_id}",
        }
