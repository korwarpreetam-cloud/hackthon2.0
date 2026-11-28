import uuid
from typing import List, Dict, Any
from pydantic import BaseModel

from backend.app.ai.llm_client import llm_client
from backend.app.ai.prompt_manager import prompt_manager
from backend.app.extraction.schemas import ClaimItem, EvidenceItem
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.models.document import DocumentChunk


class ClaimExtractionResult(BaseModel):
    claims: List[ClaimItem]


class ClaimExtractor:
    """
    Claim Extraction Engine.
    Extracts factual claims, assertions, and statements from document chunks.
    Preserves negation, conditions, and evidence grounding.
    """

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        document_id: str,
        source_id: str,
        document_title: str = "Document",
    ) -> List[ClaimItem]:
        system_prompt, prompt = prompt_manager.get_claim_prompt(
            chunk_text=chunk.text or "",
            document_title=document_title,
        )

        result: ClaimExtractionResult = llm_client.generate_structured(
            prompt=prompt,
            target_schema=ClaimExtractionResult,
            schema_type="claim",
            system_prompt=system_prompt,
        )

        extracted_claims: List[ClaimItem] = []
        for c in result.claims:
            c.claim_id = c.claim_id or str(uuid.uuid4())
            c.document_id = document_id
            c.source_id = source_id
            c.chunk_id = chunk.id

            # Ground evidence references against chunk
            grounded_ev = []
            for ev in c.evidence_references:
                ev_item = evidence_extractor.extract_and_ground_evidence(
                    quoted_text=ev.quoted_text,
                    chunk=chunk,
                    evidence_relation=ev.evidence_relation,
                )
                grounded_ev.append(ev_item)

            if not grounded_ev and c.original_text:
                grounded_ev.append(
                    evidence_extractor.extract_and_ground_evidence(
                        quoted_text=c.original_text,
                        chunk=chunk,
                    )
                )

            c.evidence_references = grounded_ev
            extracted_claims.append(c)

        return extracted_claims


claim_extractor = ClaimExtractor()
