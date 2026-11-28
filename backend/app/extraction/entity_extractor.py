import uuid
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

from backend.app.ai.llm_client import llm_client
from backend.app.extraction.schemas import EntityMentionItem, EvidenceItem
from backend.app.extraction.enums import EntityType
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.models.document import DocumentChunk
from backend.app.context.schemas import Layer3DocumentOutput


class EntityExtractionResult(BaseModel):
    entities: List[EntityMentionItem]


class EntityExtractor:
    """
    Entity Mention Extraction Engine.
    Extracts organizational entity mentions (people, teams, projects, tools, systems).
    Seamlessly incorporates pre-resolved entities from Layer 2 (EmployeeMentions, ProjectMentions)
    and discovers newly mentioned entities in document chunks.
    """

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        document_id: str,
        source_id: str,
        layer2_context: Optional[Layer3DocumentOutput] = None,
        document_title: str = "Document",
    ) -> List[EntityMentionItem]:
        extracted_entities: List[EntityMentionItem] = []
        chunk_text = chunk.text or ""

        # 1. Reuse verified Layer 2 context mentions if present in this chunk
        if layer2_context:
            for emp in layer2_context.employee_mentions:
                if emp.original_text and emp.original_text.lower() in chunk_text.lower():
                    # Check if already added
                    if not any(e.original_text.lower() == emp.original_text.lower() for e in extracted_entities):
                        ev = evidence_extractor.extract_and_ground_evidence(
                            quoted_text=emp.original_text,
                            chunk=chunk,
                        )
                        extracted_entities.append(
                            EntityMentionItem(
                                entity_mention_id=str(uuid.uuid4()),
                                document_id=document_id,
                                source_id=source_id,
                                chunk_id=chunk.id,
                                original_text=emp.original_text,
                                entity_type=EntityType.EMPLOYEE,
                                canonical_entity_id=emp.employee_id,
                                canonical_entity_type="EMPLOYEE",
                                resolution_status=emp.resolution_status.value if hasattr(emp.resolution_status, "value") else str(emp.resolution_status),
                                mention_context=f"Role/Dept: {emp.department or 'N/A'}",
                                evidence_references=[ev],
                                extraction_confidence=emp.confidence or 0.95,
                            )
                        )

            for prj in layer2_context.project_associations:
                if prj.original_text and prj.original_text.lower() in chunk_text.lower():
                    if not any(e.original_text.lower() == prj.original_text.lower() for e in extracted_entities):
                        ev = evidence_extractor.extract_and_ground_evidence(
                            quoted_text=prj.original_text,
                            chunk=chunk,
                        )
                        extracted_entities.append(
                            EntityMentionItem(
                                entity_mention_id=str(uuid.uuid4()),
                                document_id=document_id,
                                source_id=source_id,
                                chunk_id=chunk.id,
                                original_text=prj.original_text,
                                entity_type=EntityType.PROJECT,
                                canonical_entity_id=prj.project_code,
                                canonical_entity_type="PROJECT",
                                resolution_status=prj.resolution_status.value if hasattr(prj.resolution_status, "value") else str(prj.resolution_status),
                                mention_context=prj.canonical_name,
                                evidence_references=[ev],
                                extraction_confidence=prj.confidence or 0.95,
                            )
                        )

        # 2. Extract additional entities via LLM client
        prompt = f"Extract all named organizational entities (people, teams, projects, tools, systems) from:\n{chunk_text}"
        result: EntityExtractionResult = llm_client.generate_structured(
            prompt=prompt,
            target_schema=EntityExtractionResult,
            schema_type="entity",
            system_prompt="You are an enterprise entity extractor. Output structured JSON.",
        )

        for ent in result.entities:
            # Avoid duplicating existing mentions
            if any(e.original_text.lower() == ent.original_text.lower() for e in extracted_entities):
                continue

            ent.entity_mention_id = ent.entity_mention_id or str(uuid.uuid4())
            ent.document_id = document_id
            ent.source_id = source_id
            ent.chunk_id = chunk.id

            grounded_ev = []
            for ref in ent.evidence_references:
                ev_item = evidence_extractor.extract_and_ground_evidence(
                    quoted_text=ref.quoted_text,
                    chunk=chunk,
                    evidence_relation=ref.evidence_relation,
                )
                grounded_ev.append(ev_item)

            if not grounded_ev and ent.original_text:
                grounded_ev.append(
                    evidence_extractor.extract_and_ground_evidence(
                        quoted_text=ent.original_text,
                        chunk=chunk,
                    )
                )

            ent.evidence_references = grounded_ev
            extracted_entities.append(ent)

        return extracted_entities


entity_extractor = EntityExtractor()
