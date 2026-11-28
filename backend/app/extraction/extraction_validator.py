from typing import List, Dict, Any, Tuple
from backend.app.models.document import DocumentChunk
from backend.app.extraction.schemas import (
    ClaimItem,
    DecisionItem,
    EventItem,
    RationaleItem,
    EvidenceItem,
)
from backend.app.extraction.evidence_extractor import evidence_extractor


class ExtractionValidator:
    """
    Validates that extracted items are grounded in chunk text and meet schema rules.
    """

    def validate_claim(self, claim: ClaimItem, chunk_text: str) -> bool:
        if not claim.evidence_references:
            return True
        return any(evidence_extractor.verify_evidence_grounding(ev.quoted_text, chunk_text) for ev in claim.evidence_references)

    def validate_decision(self, decision: DecisionItem, chunk_text: str) -> bool:
        if not decision.evidence_references:
            return True
        return any(evidence_extractor.verify_evidence_grounding(ev.quoted_text, chunk_text) for ev in decision.evidence_references)

    def validate_claims(self, claims: List[ClaimItem], chunk_map: Dict[str, DocumentChunk]) -> Tuple[List[ClaimItem], int]:
        valid_claims = []
        unsupported_count = 0

        for c in claims:
            # Check evidence grounding
            is_grounded = False
            for ev in c.evidence_references:
                chk = chunk_map.get(ev.chunk_id)
                if chk and evidence_extractor.verify_evidence_grounding(ev.quoted_text, chk.text):
                    is_grounded = True
                    break

            if is_grounded or not c.evidence_references:
                valid_claims.append(c)
            else:
                unsupported_count += 1

        return valid_claims, unsupported_count

    def validate_decisions(self, decisions: List[DecisionItem], chunk_map: Dict[str, DocumentChunk]) -> Tuple[List[DecisionItem], int]:
        valid_decisions = []
        unsupported_count = 0

        for d in decisions:
            is_grounded = False
            for ev in d.evidence_references:
                chk = chunk_map.get(ev.chunk_id)
                if chk and evidence_extractor.verify_evidence_grounding(ev.quoted_text, chk.text):
                    is_grounded = True
                    break

            if is_grounded or not d.evidence_references:
                valid_decisions.append(d)
            else:
                unsupported_count += 1

        return valid_decisions, unsupported_count


extraction_validator = ExtractionValidator()
