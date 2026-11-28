import uuid
import re
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from backend.app.normalization.schemas import NormalizedClaimRecord, ProvenanceLink
from backend.app.validation.enums import ClaimValidationOutcome, EvidenceVerificationOutcome, TemporalValidationOutcome
from backend.app.validation.schemas import ValidatedClaimRecord, EvidenceVerificationRecord
from backend.app.validation.temporal.temporal_validity_service import TemporalValidityService


class ClaimValidationService:
    """
    Evaluates whether normalized claims are adequately supported by their source evidence.
    Strictly distinguishes recommendations and proposals from verified approvals and completions.
    """

    def __init__(self, db: Session, temporal_service: Optional[TemporalValidityService] = None):
        self.db = db
        self.temporal_service = temporal_service or TemporalValidityService()

    def validate_claim(
        self,
        claim: NormalizedClaimRecord,
        verified_evidence: List[EvidenceVerificationRecord],
    ) -> ValidatedClaimRecord:
        claim_id = claim.normalized_claim_id
        claim_text = (
            getattr(claim, "canonical_claim_text", None)
            or (claim.original_statements[0] if getattr(claim, "original_statements", None) else "")
            or f"{getattr(claim, 'normalized_predicate', '')} {getattr(claim, 'normalized_object', '')}"
        )
        text = claim_text.lower()

        # 1. Evidence Existence & Provenance Check
        valid_evidences = [
            e for e in verified_evidence
            if e.verification_status in [
                EvidenceVerificationOutcome.VERIFIED_EXACT,
                EvidenceVerificationOutcome.VERIFIED_NORMALIZED_SOURCE,
                EvidenceVerificationOutcome.OFFSET_MISMATCH,
            ]
        ]

        if not verified_evidence or not valid_evidences:
            return ValidatedClaimRecord(
                validated_claim_id=f"vc_{uuid.uuid4().hex[:12]}",
                normalized_claim_id=claim_id,
                canonical_claim_text=claim_text,
                validation_outcome=ClaimValidationOutcome.INSUFFICIENT_EVIDENCE,
                supporting_evidence_ids=[],
                contradicting_evidence_ids=[],
                temporal_status=TemporalValidationOutcome.CURRENT,
                confidence_score=0.2,
                explanation="No verified source evidence found to ground this claim.",
                unresolved_reason="Quoted evidence was missing, broken, or not found in source text.",
            )

        supporting_ids = [e.evidence_id for e in valid_evidences]
        all_quotes = " ".join([e.quoted_text.lower() for e in valid_evidences])

        # 2. Modality & Proposition Alignment Checks
        # Rule: A proposal, recommendation, or intention must NOT be converted into an approval or fact!
        is_approval_claim = any(kw in text for kw in ["approved", "signed off", "authorized", "completed", "finalized"])
        is_proposal_evidence = any(kw in all_quotes for kw in ["should", "propose", "proposal", "plan to", "planned", "recommend", "discussing", "suggest"])
        has_explicit_approval_in_evidence = any(kw in all_quotes for kw in ["approved", "authorized", "signed off", "confirmed", "finalized", "passed"])

        if is_approval_claim and is_proposal_evidence and not has_explicit_approval_in_evidence:
            return ValidatedClaimRecord(
                validated_claim_id=f"vc_{uuid.uuid4().hex[:12]}",
                normalized_claim_id=claim_id,
                canonical_claim_text=claim_text,
                validation_outcome=ClaimValidationOutcome.INSUFFICIENT_EVIDENCE,
                supporting_evidence_ids=supporting_ids,
                contradicting_evidence_ids=[],
                temporal_status=TemporalValidationOutcome.CURRENT,
                confidence_score=0.35,
                explanation="Claim asserts an approved or completed action, but evidence only documents a proposal or recommendation.",
                unresolved_reason="Lack of formal approval confirmation in cited source text.",
            )

        # 3. Direct Contradiction Check within evidence
        negation_evidence = any(kw in all_quotes for kw in ["did not approve", "rejected", "declined", "cancelled", "denied", "not approved"])
        if is_approval_claim and negation_evidence:
            return ValidatedClaimRecord(
                validated_claim_id=f"vc_{uuid.uuid4().hex[:12]}",
                normalized_claim_id=claim_id,
                canonical_claim_text=claim_text,
                validation_outcome=ClaimValidationOutcome.CONTRADICTED,
                supporting_evidence_ids=[],
                contradicting_evidence_ids=supporting_ids,
                temporal_status=TemporalValidationOutcome.CURRENT,
                confidence_score=0.95,
                explanation="Claim is directly contradicted by explicit rejection or cancellation stated in source evidence.",
            )

        # 4. Temporal Validity Evaluation
        temporal_outcome, temp_expl = self.temporal_service.evaluate_temporal_expression(
            claim.normalized_time
        )

        outcome = ClaimValidationOutcome.SUPPORTED
        if temporal_outcome == TemporalValidationOutcome.EXPIRED:
            outcome = ClaimValidationOutcome.EXPIRED
        elif temporal_outcome == TemporalValidationOutcome.HISTORICALLY_VALID:
            outcome = ClaimValidationOutcome.SUPPORTED  # historically valid is still supported

        return ValidatedClaimRecord(
            validated_claim_id=f"vc_{uuid.uuid4().hex[:12]}",
            normalized_claim_id=claim_id,
            canonical_claim_text=claim_text,
            validation_outcome=outcome,
            supporting_evidence_ids=supporting_ids,
            contradicting_evidence_ids=[],
            temporal_status=temporal_outcome,
            confidence_score=claim.confidence or 1.0,
            explanation=f"Claim is directly supported by {len(valid_evidences)} verified evidence span(s). {temp_expl}",
        )
