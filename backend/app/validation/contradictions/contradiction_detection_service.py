import uuid
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from backend.app.normalization.schemas import ConflictCandidateRecord, NormalizedClaimRecord
from backend.app.validation.enums import ContradictionOutcome, QuantitativeValidationOutcome
from backend.app.validation.schemas import ContradictionAssessmentRecord
from backend.app.validation.quantitative.quantitative_validator import QuantitativeValidator


class ContradictionDetectionService:
    """
    Evaluates candidate contradictions from Layer 4.
    Distinguishes temporal evolution, currency/unit differences, and genuine contradictions.
    Never resolves a conflict solely based on document recency.
    """

    def __init__(self, db: Session):
        self.db = db
        self.quant_validator = QuantitativeValidator()

    def evaluate_contradiction_candidate(
        self,
        candidate: ConflictCandidateRecord,
        claims_map: Dict[str, NormalizedClaimRecord],
        fx_rates: Optional[Dict[str, float]] = None,
        rate_metadata: Optional[Dict[str, Any]] = None,
    ) -> ContradictionAssessmentRecord:
        cid = candidate.conflict_candidate_id
        involved = candidate.involved_record_ids

        # Look up involved claims if present
        claim1 = claims_map.get(involved[0]) if len(involved) > 0 else None
        claim2 = claims_map.get(involved[1]) if len(involved) > 1 else None

        # 1. Temporal Difference Check
        # If the candidate was marked as temporal difference or if claims have different temporal anchors
        if (
            candidate.conflict_category == "TEMPORAL_DIFFERENCE"
            or (claim1 and claim2 and claim1.normalized_time and claim2.normalized_time and claim1.normalized_time != claim2.normalized_time)
        ):
            time1 = claim1.normalized_time if claim1 else "Period 1"
            time2 = claim2.normalized_time if claim2 else "Period 2"
            expl = f"Records apply to distinct temporal periods ({time1} vs {time2}). Represents valid temporal update/evolution, not a contradiction."
            return ContradictionAssessmentRecord(
                contradiction_id=f"contra_{uuid.uuid4().hex[:12]}",
                conflict_candidate_id=cid,
                conflict_category=candidate.conflict_category.value if hasattr(candidate.conflict_category, "value") else str(candidate.conflict_category),
                primary_record_id=involved[0] if involved else "",
                conflicting_record_id=involved[1] if len(involved) > 1 else "",
                outcome=ContradictionOutcome.TEMPORAL_UPDATE,
                is_genuine_contradiction=False,
                temporal_evolution_explanation=expl,
                explanation=expl,
            )

        # 2. Multi-Currency Safeguard Check
        if claim1 and claim2 and claim1.normalized_unit and claim2.normalized_unit:
            u1 = claim1.normalized_unit.upper()
            u2 = claim2.normalized_unit.upper()
            if u1 != u2:
                try:
                    v1 = float(claim1.normalized_value or 0)
                    v2 = float(claim2.normalized_value or 0)
                except ValueError:
                    v1, v2 = 0.0, 0.0

                quant_outcome, fx_meta, quant_expl = self.quant_validator.compare_monetary_values(
                    val1=v1, unit1=u1, val2=v2, unit2=u2, fx_rates=fx_rates, rate_metadata=rate_metadata
                )

                if quant_outcome == QuantitativeValidationOutcome.CURRENCY_COMPARISON_UNAVAILABLE:
                    return ContradictionAssessmentRecord(
                        contradiction_id=f"contra_{uuid.uuid4().hex[:12]}",
                        conflict_candidate_id=cid,
                        conflict_category=candidate.conflict_category.value if hasattr(candidate.conflict_category, "value") else str(candidate.conflict_category),
                        primary_record_id=involved[0] if involved else "",
                        conflicting_record_id=involved[1] if len(involved) > 1 else "",
                        outcome=ContradictionOutcome.UNIT_OR_CURRENCY_DIFFERENCE,
                        is_genuine_contradiction=False,
                        currency_conversion_metadata=fx_meta,
                        explanation=quant_expl,
                    )

        # 3. Genuine Contradiction
        expl = (
            f"Genuine contradiction confirmed: {candidate.description}. "
            f"Sources assert contradictory values/outcomes for the same scope and period without an established temporal update."
        )
        return ContradictionAssessmentRecord(
            contradiction_id=f"contra_{uuid.uuid4().hex[:12]}",
            conflict_candidate_id=cid,
            conflict_category=candidate.conflict_category.value if hasattr(candidate.conflict_category, "value") else str(candidate.conflict_category),
            primary_record_id=involved[0] if involved else "",
            conflicting_record_id=involved[1] if len(involved) > 1 else "",
            outcome=ContradictionOutcome.CONFIRMED_CONTRADICTION,
            is_genuine_contradiction=True,
            explanation=expl,
        )
