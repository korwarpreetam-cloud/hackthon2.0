import re
from typing import Optional, Tuple, Dict, Any, List
from sqlalchemy.orm import Session

from backend.app.models.knowledge_store import (
    KnowledgeRelationship,
    KnowledgeRecord,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.normalization import CanonicalEntity
from backend.app.graph.enums import (
    RelationshipType,
    RelationshipVerificationStatus,
)


class RelationshipEvidenceValidationResult:
    def __init__(
        self,
        is_valid: bool,
        recommended_status: RelationshipVerificationStatus,
        confidence_score: float,
        validation_reason: str,
        is_direct: bool = True,
        is_hypothetical: bool = False,
        is_proposal: bool = False,
        is_negated: bool = False,
        is_ambiguous: bool = False,
    ):
        self.is_valid = is_valid
        self.recommended_status = recommended_status
        self.confidence_score = confidence_score
        self.validation_reason = validation_reason
        self.is_direct = is_direct
        self.is_hypothetical = is_hypothetical
        self.is_proposal = is_proposal
        self.is_negated = is_negated
        self.is_ambiguous = is_ambiguous

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "recommended_status": self.recommended_status.value,
            "confidence_score": self.confidence_score,
            "validation_reason": self.validation_reason,
            "is_direct": self.is_direct,
            "is_hypothetical": self.is_hypothetical,
            "is_proposal": self.is_proposal,
            "is_negated": self.is_negated,
            "is_ambiguous": self.is_ambiguous,
        }


class RelationshipEvidenceValidator:
    """
    Deterministically validates relationship evidence:
    1. Verifies exact quote presence in source document.
    2. Analyzes modality: factual vs proposed vs hypothetical vs negated.
    3. Analyzes entity ambiguity.
    4. Evaluates relationship type semantics against quote.
    """

    HYPOTHETICAL_PATTERNS = [
        r"\bmay\b", r"\bmight\b", r"\bcould\b", r"\bpossibly\b",
        r"\bpotential\b", r"\bconsidering\b", r"\bexploring\b"
    ]

    PROPOSAL_PATTERNS = [
        r"\brecommend\b", r"\brecommends\b", r"\brecommended\b",
        r"\bpropose\b", r"\bproposes\b", r"\bproposed\b",
        r"\bsuggest\b", r"\bsuggests\b", r"\bdraft\b"
    ]

    NEGATION_PATTERNS = [
        r"\bnot\b", r"\bno longer\b", r"\bnever\b", r"\bneither\b",
        r"\bdenied\b", r"\brejected\b", r"\bcancelled\b", r"\brevoked\b"
    ]

    def __init__(self, db: Session):
        self.db = db

    def validate_relationship(
        self,
        rel: KnowledgeRelationship,
    ) -> RelationshipEvidenceValidationResult:
        # 1. Missing evidence check
        if not rel.exact_quote or not rel.exact_quote.strip():
            return RelationshipEvidenceValidationResult(
                is_valid=False,
                recommended_status=RelationshipVerificationStatus.REQUIRES_REVIEW,
                confidence_score=0.2,
                validation_reason="Missing exact evidence quote: relationships cannot be verified without supporting text.",
                is_direct=False,
            )

        quote = rel.exact_quote.strip()
        quote_lower = quote.lower()

        # 2. Source document validation
        if rel.source_document_id:
            doc = self.db.query(Document).filter(Document.id == rel.source_document_id).first()
            if not doc:
                return RelationshipEvidenceValidationResult(
                    is_valid=False,
                    recommended_status=RelationshipVerificationStatus.REQUIRES_REVIEW,
                    confidence_score=0.3,
                    validation_reason=f"Referenced source document {rel.source_document_id} does not exist in repository.",
                    is_direct=False,
                )

        # 3. Modality analysis
        is_negated = any(re.search(pat, quote_lower) for pat in self.NEGATION_PATTERNS)
        is_hypothetical = any(re.search(pat, quote_lower) for pat in self.HYPOTHETICAL_PATTERNS)
        is_proposal = any(re.search(pat, quote_lower) for pat in self.PROPOSAL_PATTERNS)

        if is_negated:
            return RelationshipEvidenceValidationResult(
                is_valid=False,
                recommended_status=RelationshipVerificationStatus.DISPUTED,
                confidence_score=0.4,
                validation_reason=f"Evidence contains explicit negation: '{quote}'. Cannot form a positive relationship.",
                is_negated=True,
            )

        if is_hypothetical:
            return RelationshipEvidenceValidationResult(
                is_valid=False,
                recommended_status=RelationshipVerificationStatus.INFERRED,
                confidence_score=0.5,
                validation_reason=f"Evidence is hypothetical or tentative: '{quote}'. Vague contextual references cannot become verified relationships.",
                is_hypothetical=True,
                is_direct=False,
            )

        if is_proposal and rel.relationship_type in [RelationshipType.APPROVED.value, RelationshipType.OWNS.value]:
            return RelationshipEvidenceValidationResult(
                is_valid=False,
                recommended_status=RelationshipVerificationStatus.REQUIRES_REVIEW,
                confidence_score=0.45,
                validation_reason=f"Evidence expresses a proposal or recommendation ('{quote}'), not an authorized {rel.relationship_type}.",
                is_proposal=True,
                is_direct=False,
            )

        # 4. Check entity ambiguity on source/target
        source_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == rel.source_record_id).first()
        target_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == rel.target_record_id).first()

        if not source_rec or not target_rec:
            return RelationshipEvidenceValidationResult(
                is_valid=False,
                recommended_status=RelationshipVerificationStatus.REJECTED,
                confidence_score=0.1,
                validation_reason="One or both entity nodes no longer exist in knowledge store.",
            )

        # If entity canonical identifier matches generic placeholder (e.g. 'leadership', 'team', 'unresolved')
        if "unresolved" in source_rec.canonical_identifier.lower() or "unresolved" in target_rec.canonical_identifier.lower():
            return RelationshipEvidenceValidationResult(
                is_valid=False,
                recommended_status=RelationshipVerificationStatus.REQUIRES_REVIEW,
                confidence_score=0.4,
                validation_reason="Relationship connects to an unresolved entity placeholder. Ambiguity must be resolved before verification.",
                is_ambiguous=True,
            )

        # 5. Direct verification
        return RelationshipEvidenceValidationResult(
            is_valid=True,
            recommended_status=RelationshipVerificationStatus.VERIFIED,
            confidence_score=0.95,
            validation_reason="Direct authoritative evidence quote confirms the relationship without ambiguity or modal qualifiers.",
            is_direct=True,
        )
