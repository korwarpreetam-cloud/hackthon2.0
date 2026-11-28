import re
from datetime import datetime, timezone
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.document import Document, DocumentChunk
from backend.app.normalization.schemas import ProvenanceLink
from backend.app.validation.enums import EvidenceVerificationOutcome
from backend.app.validation.schemas import EvidenceVerificationRecord


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


class EvidenceVerificationService:
    """
    Verifies that every evidence reference / ProvenanceLink is traceable to an actual
    source document, and verifies quote presence and character offset accuracy.
    """

    def __init__(self, db: Session):
        self.db = db

    def verify_provenance_link(
        self,
        link: ProvenanceLink,
        run_id: str,
    ) -> EvidenceVerificationRecord:
        doc_id = link.document_id
        chunk_id = link.chunk_id
        quoted_text = link.quoted_text or ""
        start_pos = link.start_position
        end_pos = link.end_position
        evidence_id = link.evidence_id or f"ev_{link.source_record_id}"

        # 1. Document Existence Check
        doc = self.db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return EvidenceVerificationRecord(
                evidence_id=evidence_id,
                source_document_id=doc_id,
                source_chunk_id=chunk_id,
                source_record_id=link.source_record_id,
                quoted_text=quoted_text,
                verification_status=EvidenceVerificationOutcome.SOURCE_MISSING,
                exact_match=False,
                offset_validation_status="DOCUMENT_NOT_FOUND",
                comparison_method="NONE",
                source_integrity_status="DOCUMENT_MISSING",
                validation_reason=f"Document {doc_id} not found in database.",
            )

        # 2. Chunk Existence Check
        chunk = None
        source_text = doc.raw_text or doc.cleaned_text or ""

        if chunk_id:
            chunk = self.db.query(DocumentChunk).filter(DocumentChunk.id == chunk_id).first()
            if chunk and chunk.text:
                source_text = chunk.text

        if not quoted_text:
            return EvidenceVerificationRecord(
                evidence_id=evidence_id,
                source_document_id=doc_id,
                source_chunk_id=chunk_id,
                source_record_id=link.source_record_id,
                quoted_text="",
                verification_status=EvidenceVerificationOutcome.PROVENANCE_BROKEN,
                exact_match=False,
                offset_validation_status="NO_QUOTED_TEXT",
                comparison_method="NONE",
                source_integrity_status="EMPTY_PROVENANCE_QUOTE",
                validation_reason="Evidence link contains empty quoted text.",
            )

        # 3. Exact Quotation Matching
        if quoted_text in source_text:
            # Check offsets
            actual_start = source_text.find(quoted_text)
            actual_end = actual_start + len(quoted_text)

            offset_status = "EXACT_OFFSET_MATCH"
            exact_offset = True
            if start_pos is not None and (start_pos != actual_start or end_pos != actual_end):
                offset_status = f"OFFSET_DRIFT (claimed {start_pos}-{end_pos}, actual {actual_start}-{actual_end})"
                exact_offset = False

            return EvidenceVerificationRecord(
                evidence_id=evidence_id,
                source_document_id=doc_id,
                source_chunk_id=chunk_id,
                source_record_id=link.source_record_id,
                quoted_text=quoted_text,
                verification_status=EvidenceVerificationOutcome.VERIFIED_EXACT if exact_offset else EvidenceVerificationOutcome.OFFSET_MISMATCH,
                exact_match=True,
                offset_validation_status=offset_status,
                comparison_method="EXACT_SUBSTRING",
                source_integrity_status="INTACT",
                validation_reason="Exact quotation verified in source text.",
            )

        # 4. Normalized Source Matching (Whitespace / Punctuation / Lowercase)
        norm_quote = normalize_whitespace(quoted_text)
        norm_source = normalize_whitespace(source_text)

        if norm_quote in norm_source:
            return EvidenceVerificationRecord(
                evidence_id=evidence_id,
                source_document_id=doc_id,
                source_chunk_id=chunk_id,
                source_record_id=link.source_record_id,
                quoted_text=quoted_text,
                verification_status=EvidenceVerificationOutcome.VERIFIED_NORMALIZED_SOURCE,
                exact_match=False,
                offset_validation_status="NORMALIZED_MATCH_APPROXIMATE_OFFSETS",
                comparison_method="NORMALIZED_WHITESPACE",
                source_integrity_status="INTACT_WITH_FORMATTING_DIFFERENCES",
                validation_reason="Quote matched source text after whitespace/formatting normalization.",
            )

        # 5. Quote Not Found
        return EvidenceVerificationRecord(
            evidence_id=evidence_id,
            source_document_id=doc_id,
            source_chunk_id=chunk_id,
            source_record_id=link.source_record_id,
            quoted_text=quoted_text,
            verification_status=EvidenceVerificationOutcome.QUOTE_NOT_FOUND,
            exact_match=False,
            offset_validation_status="QUOTE_ABSENT_IN_SOURCE",
            comparison_method="SUBSTRING_SEARCH_FAILED",
            source_integrity_status="QUOTE_MISSING_OR_CORRUPTED",
            validation_reason="Quoted text not found in referenced chunk or document.",
        )
