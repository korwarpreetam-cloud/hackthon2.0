import uuid
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.app.models.normalization import NormalizedRelationship
from backend.app.normalization.enums import NormalizedRelationshipStatus
from backend.app.normalization.common import normalize_text
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager


class RelationshipConsolidator:
    """
    Consolidates relationships between canonical entities.
    Eliminates redundant cross-document edges, preserves temporal anchors,
    and maintains provenance chains.
    """

    def __init__(self, db: Session, provenance_mgr: Optional[ProvenanceManager] = None):
        self.db = db
        self.provenance_mgr = provenance_mgr or ProvenanceManager(db)

    def consolidate_relationship(
        self,
        source_canonical_id: str,
        relationship_type: str,
        target_canonical_id: str,
        temporal_anchor: Optional[str] = None,
        confidence_score: float = 1.0,
        document_id: Optional[str] = None,
        chunk_id: Optional[str] = None,
        source_id: Optional[str] = None,
        raw_quote: Optional[str] = None,
        char_start: Optional[int] = None,
        char_end: Optional[int] = None,
        classification: str = "INTERNAL",
    ) -> Tuple[NormalizedRelationship, bool]:
        norm_type = relationship_type.strip().upper()

        existing = self.db.query(NormalizedRelationship).filter(
            NormalizedRelationship.source_entity_id == source_canonical_id,
            NormalizedRelationship.relationship_type == norm_type,
            NormalizedRelationship.target_entity_id == target_canonical_id,
        ).first()

        if existing:
            # Relationship edge already established
            if document_id:
                self.provenance_mgr.record_provenance(
                    target_id=existing.id,
                    target_type="RELATIONSHIP",
                    document_id=document_id,
                    chunk_id=chunk_id,
                    source_id=source_id,
                    raw_quote=raw_quote,
                    char_start=char_start,
                    char_end=char_end,
                )
            return existing, False

        rel = NormalizedRelationship(
            id=f"rel_{uuid.uuid4().hex[:12]}",
            source_entity_id=source_canonical_id,
            relationship_type=norm_type,
            target_entity_id=target_canonical_id,
            status=NormalizedRelationshipStatus.CONFIRMED.value,
            confidence_score=confidence_score,
            temporal_anchor=temporal_anchor,
            document_id=document_id,
            classification=classification,
        )
        self.db.add(rel)
        self.db.flush()

        if document_id:
            self.provenance_mgr.record_provenance(
                target_id=rel.id,
                target_type="RELATIONSHIP",
                document_id=document_id,
                chunk_id=chunk_id,
                source_id=source_id,
                raw_quote=raw_quote,
                char_start=char_start,
                char_end=char_end,
            )

        return rel, True
