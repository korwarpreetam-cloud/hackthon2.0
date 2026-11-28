import uuid
from typing import List, Dict, Any
from pydantic import BaseModel

from backend.app.ai.llm_client import llm_client
from backend.app.ai.prompt_manager import prompt_manager
from backend.app.extraction.schemas import DecisionItem, EvidenceItem
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.models.document import DocumentChunk


class DecisionExtractionResult(BaseModel):
    decisions: List[DecisionItem]


class DecisionExtractor:
    """
    Decision Extraction Engine.
    Identifies organizational decisions, proposals, changes, and approvals.
    Maintains exact source language (e.g. APPROVED_AS_STATED vs PROPOSED).
    """

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        document_id: str,
        source_id: str,
        document_title: str = "Document",
    ) -> List[DecisionItem]:
        system_prompt, prompt = prompt_manager.get_decision_prompt(
            chunk_text=chunk.text or "",
            document_title=document_title,
        )

        result: DecisionExtractionResult = llm_client.generate_structured(
            prompt=prompt,
            target_schema=DecisionExtractionResult,
            schema_type="decision",
            system_prompt=system_prompt,
        )

        extracted_decisions: List[DecisionItem] = []
        for d in result.decisions:
            d.decision_record_id = d.decision_record_id or str(uuid.uuid4())
            d.document_id = document_id
            d.source_id = source_id
            d.chunk_id = chunk.id

            grounded_ev = []
            for ev in d.evidence_references:
                ev_item = evidence_extractor.extract_and_ground_evidence(
                    quoted_text=ev.quoted_text,
                    chunk=chunk,
                    evidence_relation=ev.evidence_relation,
                )
                grounded_ev.append(ev_item)

            if not grounded_ev and d.decision_description:
                grounded_ev.append(
                    evidence_extractor.extract_and_ground_evidence(
                        quoted_text=d.decision_description,
                        chunk=chunk,
                    )
                )

            # Hard Safeguard: Proposal vs Approval Rule
            desc_lower = (d.decision_description or "").lower()
            quotes_lower = " ".join([ev.quoted_text.lower() for ev in grounded_ev])
            combined_text = f"{desc_lower} {quotes_lower}"

            has_rec = any(w in combined_text for w in ["recommend", "recommends", "propose", "proposes", "proposal", "suggest"])
            has_appr = any(w in combined_text for w in ["approved", "approves", "authorized", "authorizes", "confirmed", "signed off"])

            if has_rec and not has_appr:
                d.stated_status = "PROPOSED"
            elif any(w in combined_text for w in ["reversed", "revoked", "withdrawn", "cancelled"]):
                d.stated_status = "REVERSED"
            elif any(w in combined_text for w in ["implemented", "deployed", "operationalized"]):
                d.stated_status = "IMPLEMENTED"

            d.evidence_references = grounded_ev
            extracted_decisions.append(d)

        return extracted_decisions


decision_extractor = DecisionExtractor()
