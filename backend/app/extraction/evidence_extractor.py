import uuid
from typing import List, Optional, Tuple
from backend.app.extraction.schemas import EvidenceItem
from backend.app.models.document import DocumentChunk
from backend.app.extraction.enums import EvidenceRelation


class EvidenceExtractor:
    """
    Extracts, grounds, and verifies evidence quotes against source document chunks.
    Preserves exact provenance (chunk_id, page_number, section_title, start_pos, end_pos).
    """

    def extract_and_ground_evidence(
        self,
        quoted_text: str,
        chunk: DocumentChunk,
        evidence_relation: EvidenceRelation = EvidenceRelation.SUPPORTS,
    ) -> EvidenceItem:
        chunk_text = chunk.text or ""
        clean_quote = quoted_text.strip()

        start_pos = None
        end_pos = None

        # Verify quote presence in source chunk
        find_idx = chunk_text.find(clean_quote)
        if find_idx != -1:
            start_pos = (chunk.start_position or 0) + find_idx
            end_pos = start_pos + len(clean_quote)

        return EvidenceItem(
            evidence_id=str(uuid.uuid4()),
            chunk_id=chunk.id,
            page_number=chunk.page_number,
            section_title=chunk.section_title,
            start_position=start_pos,
            end_position=end_pos,
            quoted_text=clean_quote,
            evidence_relation=evidence_relation,
        )

    def verify_evidence_grounding(self, quote: str, chunk_text: str) -> bool:
        """Checks if quoted text is present or substantially aligned in chunk text."""
        if not quote or not chunk_text:
            return False
        clean_quote = " ".join(quote.lower().split())
        clean_chunk = " ".join(chunk_text.lower().split())
        return clean_quote in clean_chunk


evidence_extractor = EvidenceExtractor()
