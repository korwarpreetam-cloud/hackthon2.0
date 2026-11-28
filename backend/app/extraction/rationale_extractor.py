import uuid
from typing import List, Dict, Any
from pydantic import BaseModel

from backend.app.ai.llm_client import llm_client
from backend.app.ai.prompt_manager import prompt_manager
from backend.app.extraction.schemas import RationaleItem, EvidenceItem
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.models.document import DocumentChunk


class RationaleExtractionResult(BaseModel):
    rationales: List[RationaleItem]


class RationaleExtractor:
    """
    Rationale Extraction Engine.
    Extracts business justifications, constraints, technical drivers, and risks
    that support or explain organizational decisions and actions.
    """

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        document_id: str,
        related_decision_id: str = None,
        document_title: str = "Document",
    ) -> List[RationaleItem]:
        system_prompt, prompt = prompt_manager.get_rationale_prompt(
            chunk_text=chunk.text or "",
            document_title=document_title,
        )

        result: RationaleExtractionResult = llm_client.generate_structured(
            prompt=prompt,
            target_schema=RationaleExtractionResult,
            schema_type="rationale",
            system_prompt=system_prompt,
        )

        extracted_rationales: List[RationaleItem] = []
        for r in result.rationales:
            r.rationale_id = r.rationale_id or str(uuid.uuid4())
            r.document_id = document_id
            r.chunk_id = chunk.id
            if related_decision_id and not r.related_decision_id:
                r.related_decision_id = related_decision_id

            grounded_ev = []
            for ref in r.evidence_references:
                ev_item = evidence_extractor.extract_and_ground_evidence(
                    quoted_text=ref.quoted_text,
                    chunk=chunk,
                    evidence_relation=ref.evidence_relation,
                )
                grounded_ev.append(ev_item)

            if not grounded_ev and r.rationale_text:
                grounded_ev.append(
                    evidence_extractor.extract_and_ground_evidence(
                        quoted_text=r.rationale_text,
                        chunk=chunk,
                    )
                )

            r.evidence_references = grounded_ev
            extracted_rationales.append(r)

        return extracted_rationales


rationale_extractor = RationaleExtractor()
