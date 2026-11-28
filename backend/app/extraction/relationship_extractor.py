import uuid
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

from backend.app.ai.llm_client import llm_client
from backend.app.ai.prompt_manager import prompt_manager
from backend.app.extraction.schemas import (
    RelationshipCandidateItem,
    ClaimItem,
    DecisionItem,
    EventItem,
    RationaleItem,
    EvidenceItem,
)
from backend.app.extraction.enums import (
    ExtractedRelationshipType,
    ExtractedRelationshipStatus,
)
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.models.document import DocumentChunk


class RelationshipExtractionResult(BaseModel):
    relationships: List[RelationshipCandidateItem]


class RelationshipExtractor:
    """
    Candidate Relationship Extraction Engine.
    Discovers causal, explanatory, temporal, and hierarchical connections
    between claims, decisions, events, and rationales within chunks and across the document.
    """

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        claims: List[ClaimItem],
        decisions: List[DecisionItem],
        events: List[EventItem],
        rationales: List[RationaleItem],
        document_title: str = "Document",
    ) -> List[RelationshipCandidateItem]:
        system_prompt, prompt = prompt_manager.get_relationship_prompt(
            chunk_text=chunk.text or "",
            document_title=document_title,
        )

        result: RelationshipExtractionResult = llm_client.generate_structured(
            prompt=prompt,
            target_schema=RelationshipExtractionResult,
            schema_type="relationship",
            system_prompt=system_prompt,
        )

        extracted_relationships: List[RelationshipCandidateItem] = []

        # 1. Add LLM extracted candidate relationships
        for rel in result.relationships:
            rel.relationship_id = rel.relationship_id or str(uuid.uuid4())
            grounded_ev = []
            for ref in rel.evidence_references:
                ev_item = evidence_extractor.extract_and_ground_evidence(
                    quoted_text=ref.quoted_text,
                    chunk=chunk,
                    evidence_relation=ref.evidence_relation,
                )
                grounded_ev.append(ev_item)

            if not grounded_ev and chunk.text:
                grounded_ev.append(
                    evidence_extractor.extract_and_ground_evidence(
                        quoted_text=chunk.text[:100],
                        chunk=chunk,
                    )
                )

            rel.evidence_references = grounded_ev
            extracted_relationships.append(rel)

        # 2. Heuristically infer structural links between co-located items in the same chunk
        # E.g., If rationale and decision are both extracted in this chunk:
        for r in rationales:
            if r.chunk_id == chunk.id:
                for d in decisions:
                    if d.chunk_id == chunk.id:
                        # Add RATIONALE_SUPPORTS_DECISION candidate
                        if not any(
                            rel.source_record_id == r.rationale_id
                            and rel.target_record_id == d.decision_record_id
                            for rel in extracted_relationships
                        ):
                            extracted_relationships.append(
                                RelationshipCandidateItem(
                                    relationship_id=str(uuid.uuid4()),
                                    source_record_id=r.rationale_id or str(uuid.uuid4()),
                                    source_record_type="RATIONALE",
                                    target_record_id=d.decision_record_id or str(uuid.uuid4()),
                                    target_record_type="DECISION",
                                    relationship_type=ExtractedRelationshipType.RATIONALE_SUPPORTS_DECISION,
                                    evidence_references=r.evidence_references or d.evidence_references,
                                    extraction_confidence=0.88,
                                    resolution_status=ExtractedRelationshipStatus.CANDIDATE,
                                )
                            )

        # Co-located decision and event (e.g. event triggered decision or decision produces event)
        for d in decisions:
            if d.chunk_id == chunk.id:
                for ev in events:
                    if ev.chunk_id == chunk.id:
                        if not any(
                            rel.source_record_id == d.decision_record_id
                            and rel.target_record_id == ev.event_id
                            for rel in extracted_relationships
                        ):
                            extracted_relationships.append(
                                RelationshipCandidateItem(
                                    relationship_id=str(uuid.uuid4()),
                                    source_record_id=d.decision_record_id or str(uuid.uuid4()),
                                    source_record_type="DECISION",
                                    target_record_id=ev.event_id or str(uuid.uuid4()),
                                    target_record_type="EVENT",
                                    relationship_type=ExtractedRelationshipType.DECISION_AFFECTS_MILESTONE,
                                    evidence_references=d.evidence_references or ev.evidence_references,
                                    extraction_confidence=0.82,
                                    resolution_status=ExtractedRelationshipStatus.CANDIDATE,
                                )
                            )

        return extracted_relationships


relationship_extractor = RelationshipExtractor()
