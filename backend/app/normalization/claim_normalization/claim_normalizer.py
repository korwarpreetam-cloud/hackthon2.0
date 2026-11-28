import uuid
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.normalization import (
    NormalizedClaim,
    ClaimGroupMember,
    CanonicalEntity,
)
from backend.app.normalization.enums import ClaimNormalizationStatus
from backend.app.normalization.schemas import NormalizedClaimRecord, ProvenanceLink
from backend.app.normalization.common import normalize_text, parse_numeric_and_unit
from backend.app.normalization.claim_normalization.claim_fingerprint import compute_claim_fingerprint
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager


class ClaimNormalizer:
    """
    Normalizes extracted claims into canonical claims.
    Handles unit and currency conversion, numeric normalization, fingerprint generation,
    deduplication across documents, and preserves conflicting claim versions.
    """

    def __init__(self, db: Session, provenance_mgr: Optional[ProvenanceManager] = None):
        self.db = db
        self.provenance_mgr = provenance_mgr or ProvenanceManager(db)

    def normalize_claim(
        self,
        raw_claim_text: str,
        subject_canonical_id: Optional[str],
        predicate: str,
        object_canonical_id: Optional[str] = None,
        raw_object_value: Optional[str] = None,
        temporal_anchor: Optional[str] = None,
        document_id: str = "",
        extracted_claim_id: Optional[str] = None,
        chunk_id: Optional[str] = None,
        source_id: Optional[str] = None,
        raw_quote: Optional[str] = None,
        char_start: Optional[int] = None,
        char_end: Optional[int] = None,
        confidence_score: float = 1.0,
        classification: str = "INTERNAL",
    ) -> Tuple[NormalizedClaim, bool, Optional[NormalizedClaim]]:
        """
        Returns (normalized_claim, is_new_record, conflicting_claim_if_any).
        """
        # Clean predicate
        clean_predicate = normalize_text(predicate)
        # Parse numeric and unit
        num_val, unit, norm_str = parse_numeric_and_unit(raw_object_value or "")
        final_object_value = norm_str or raw_object_value or ""

        fingerprint = compute_claim_fingerprint(
            subject_canonical_id=subject_canonical_id,
            predicate=clean_predicate,
            object_canonical_id=object_canonical_id,
            object_value=final_object_value,
            object_unit=unit,
            temporal_anchor=temporal_anchor,
        )

        # Check for exact duplicate via fingerprint
        existing = self.db.query(NormalizedClaim).filter(
            NormalizedClaim.fingerprint == fingerprint
        ).first()

        if existing:
            # Deduplicate by linking group member
            if extracted_claim_id:
                member = ClaimGroupMember(
                    normalized_claim_id=existing.id,
                    extracted_claim_id=extracted_claim_id,
                    document_id=document_id,
                    is_primary=False,
                )
                self.db.add(member)
            self.provenance_mgr.record_provenance(
                target_id=existing.id,
                target_type="CLAIM",
                document_id=document_id,
                chunk_id=chunk_id,
                source_id=source_id,
                raw_quote=raw_quote,
                char_start=char_start,
                char_end=char_end,
            )
            return existing, False, None

        # Check for conflicting claims: same subject + predicate + temporal anchor, but different object value
        conflicting_candidate = None
        if subject_canonical_id:
            query = self.db.query(NormalizedClaim).filter(
                NormalizedClaim.subject_entity_id == subject_canonical_id,
                NormalizedClaim.predicate == clean_predicate,
            )
            if temporal_anchor:
                query = query.filter(NormalizedClaim.temporal_anchor == temporal_anchor)

            potential_conflicts = query.all()
            for pot in potential_conflicts:
                if pot.fingerprint != fingerprint:
                    # Same assertion target, different value!
                    conflicting_candidate = pot
                    break

        status = ClaimNormalizationStatus.CANONICAL.value
        if conflicting_candidate:
            status = ClaimNormalizationStatus.CONFLICTING_VALUE.value
            conflicting_candidate.normalization_status = ClaimNormalizationStatus.CONFLICTING_VALUE.value

        norm_claim = NormalizedClaim(
            id=f"claim_{uuid.uuid4().hex[:12]}",
            canonical_claim_text=raw_claim_text,
            subject_entity_id=subject_canonical_id,
            predicate=clean_predicate,
            object_entity_id=object_canonical_id,
            object_value=final_object_value,
            object_unit=unit,
            object_numeric_value=num_val,
            temporal_anchor=temporal_anchor,
            normalization_status=status,
            confidence_score=confidence_score,
            fingerprint=fingerprint,
            classification=classification,
        )
        self.db.add(norm_claim)
        self.db.flush()

        if extracted_claim_id:
            member = ClaimGroupMember(
                normalized_claim_id=norm_claim.id,
                extracted_claim_id=extracted_claim_id,
                document_id=document_id,
                is_primary=True,
            )
            self.db.add(member)

        self.provenance_mgr.record_provenance(
            target_id=norm_claim.id,
            target_type="CLAIM",
            document_id=document_id,
            chunk_id=chunk_id,
            source_id=source_id,
            raw_quote=raw_quote,
            char_start=char_start,
            char_end=char_end,
        )

        return norm_claim, True, conflicting_candidate
