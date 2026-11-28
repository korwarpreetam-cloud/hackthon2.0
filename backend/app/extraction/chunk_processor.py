from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

from backend.app.extraction.schemas import (
    ClaimItem,
    DecisionItem,
    EventItem,
    EntityMentionItem,
    RationaleItem,
    RelationshipCandidateItem,
    EvidenceItem,
)
from backend.app.extraction.claim_extractor import claim_extractor
from backend.app.extraction.decision_extractor import decision_extractor
from backend.app.extraction.event_extractor import event_extractor
from backend.app.extraction.rationale_extractor import rationale_extractor
from backend.app.extraction.entity_extractor import entity_extractor
from backend.app.extraction.relationship_extractor import relationship_extractor
from backend.app.extraction.extraction_validator import extraction_validator
from backend.app.models.document import DocumentChunk
from backend.app.context.schemas import Layer3DocumentOutput


class ChunkProcessingResult(BaseModel):
    claims: List[ClaimItem] = Field(default_factory=list)
    decisions: List[DecisionItem] = Field(default_factory=list)
    events: List[EventItem] = Field(default_factory=list)
    entities: List[EntityMentionItem] = Field(default_factory=list)
    rationales: List[RationaleItem] = Field(default_factory=list)
    relationships: List[RelationshipCandidateItem] = Field(default_factory=list)
    evidence: List[EvidenceItem] = Field(default_factory=list)


class ChunkProcessor:
    """
    Coordinates extraction operations across individual document chunks.
    Maintains cross-extractor context, validates grounding, and collates results.
    """

    def process_chunk(
        self,
        chunk: DocumentChunk,
        document_id: str,
        source_id: str,
        document_title: str = "Document",
        layer2_context: Optional[Layer3DocumentOutput] = None,
    ) -> ChunkProcessingResult:
        result = ChunkProcessingResult()

        # 1. Extract Claims
        claims = claim_extractor.extract_from_chunk(
            chunk=chunk,
            document_id=document_id,
            source_id=source_id,
            document_title=document_title,
        )
        # Validate grounding
        valid_claims = [c for c in claims if extraction_validator.validate_claim(c, chunk.text or "")]
        result.claims.extend(valid_claims)

        # 2. Extract Decisions
        decisions = decision_extractor.extract_from_chunk(
            chunk=chunk,
            document_id=document_id,
            source_id=source_id,
            document_title=document_title,
        )
        valid_decisions = [d for d in decisions if extraction_validator.validate_decision(d, chunk.text or "")]
        result.decisions.extend(valid_decisions)

        # 3. Extract Events
        events = event_extractor.extract_from_chunk(
            chunk=chunk,
            document_id=document_id,
            source_id=source_id,
            document_title=document_title,
        )
        result.events.extend(events)

        # 4. Extract Entities
        entities = entity_extractor.extract_from_chunk(
            chunk=chunk,
            document_id=document_id,
            source_id=source_id,
            layer2_context=layer2_context,
            document_title=document_title,
        )
        result.entities.extend(entities)

        # 5. Extract Rationales (linking to decision if one exists in this chunk)
        primary_decision_id = valid_decisions[0].decision_record_id if valid_decisions else None
        rationales = rationale_extractor.extract_from_chunk(
            chunk=chunk,
            document_id=document_id,
            related_decision_id=primary_decision_id,
            document_title=document_title,
        )
        result.rationales.extend(rationales)

        # 6. Extract Candidate Relationships
        relationships = relationship_extractor.extract_from_chunk(
            chunk=chunk,
            claims=valid_claims,
            decisions=valid_decisions,
            events=events,
            rationales=rationales,
            document_title=document_title,
        )
        result.relationships.extend(relationships)

        # 7. Collect all grounded evidence items
        for c in result.claims:
            result.evidence.extend(c.evidence_references)
        for d in result.decisions:
            result.evidence.extend(d.evidence_references)
        for ev in result.events:
            result.evidence.extend(ev.evidence_references)
        for ent in result.entities:
            result.evidence.extend(ent.evidence_references)
        for r in result.rationales:
            result.evidence.extend(r.evidence_references)
        for rel in result.relationships:
            result.evidence.extend(rel.evidence_references)

        return result


chunk_processor = ChunkProcessor()
