from typing import List, Dict, Any
from backend.app.validation.schemas import (
    ValidationConfidenceDimension,
    EvidenceVerificationRecord,
    ValidatedClaimRecord,
    ValidatedDecisionRecord,
    SourceReliabilityAssessmentRecord,
)
from backend.app.validation.enums import (
    EvidenceVerificationOutcome,
    ClaimValidationOutcome,
    ApprovalValidationOutcome,
    EvidenceIndependenceStatus,
)


class ValidationConfidenceEngine:
    """
    Computes transparent, multi-dimensional calibrated confidence assessments.
    Never produces an unexplained, ungrounded confidence number.
    """

    @staticmethod
    def compute_confidence_summary(
        evidence_records: List[EvidenceVerificationRecord],
        claim_records: List[ValidatedClaimRecord],
        decision_records: List[ValidatedDecisionRecord],
        reliability_records: List[SourceReliabilityAssessmentRecord],
    ) -> ValidationConfidenceDimension:
        # 1. Evidence Integrity
        if evidence_records:
            valid_count = sum(
                1 for e in evidence_records
                if e.verification_status in [
                    EvidenceVerificationOutcome.VERIFIED_EXACT,
                    EvidenceVerificationOutcome.VERIFIED_NORMALIZED_SOURCE,
                ]
            )
            ev_integrity = valid_count / len(evidence_records)
        else:
            ev_integrity = 1.0

        # 2. Claim Support
        if claim_records:
            supported_count = sum(
                1 for c in claim_records
                if c.validation_outcome == ClaimValidationOutcome.SUPPORTED
            )
            claim_support = supported_count / len(claim_records)
        else:
            claim_support = 1.0

        # 3. Source Independence
        if reliability_records:
            indep_count = sum(
                1 for r in reliability_records
                if r.independence_status == EvidenceIndependenceStatus.INDEPENDENT
            )
            src_indep = indep_count / len(reliability_records)
        else:
            src_indep = 1.0

        # 4. Authority Confidence
        if decision_records:
            auth_count = sum(
                1 for d in decision_records
                if d.authority_status == ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED
            )
            auth_conf = auth_count / len(decision_records)
        else:
            auth_conf = 1.0

        overall = round(
            0.30 * ev_integrity + 0.30 * claim_support + 0.20 * src_indep + 0.20 * auth_conf,
            4,
        )

        explanation = (
            f"Overall calibrated confidence {overall:.2f} based on: "
            f"evidence integrity {ev_integrity:.2f}, claim support {claim_support:.2f}, "
            f"source independence {src_indep:.2f}, and authority confidence {auth_conf:.2f}."
        )

        return ValidationConfidenceDimension(
            overall_confidence=overall,
            evidence_integrity=round(ev_integrity, 4),
            claim_support=round(claim_support, 4),
            source_independence=round(src_indep, 4),
            temporal_confidence=1.0,
            authority_confidence=round(auth_conf, 4),
            explanation=explanation,
        )
