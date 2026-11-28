from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from backend.app.models.normalization import ProvenanceRecord
from backend.app.normalization.schemas import ProvenanceLink
from backend.app.normalization.exceptions import ProvenanceIntegrityError


class ProvenanceManager:
    """Manages immutable, traceable provenance links from raw source text to normalized artifacts."""

    def __init__(self, db: Session):
        self.db = db

    def record_provenance(
        self,
        target_id: str,
        target_type: str,
        document_id: str,
        chunk_id: Optional[str] = None,
        source_id: Optional[str] = None,
        raw_quote: Optional[str] = None,
        char_start: Optional[int] = None,
        char_end: Optional[int] = None,
    ) -> ProvenanceRecord:
        if not document_id:
            raise ProvenanceIntegrityError(f"Missing document_id for provenance target {target_id}")

        rec = ProvenanceRecord(
            target_id=target_id,
            target_type=target_type,
            document_id=document_id,
            chunk_id=chunk_id,
            source_id=source_id,
            raw_quote=raw_quote,
            char_start=char_start,
            char_end=char_end,
        )
        self.db.add(rec)
        return rec

    def get_provenance_links(self, target_id: str, target_type: Optional[str] = None) -> List[ProvenanceLink]:
        query = self.db.query(ProvenanceRecord).filter(ProvenanceRecord.target_id == target_id)
        if target_type:
            query = query.filter(ProvenanceRecord.target_type == target_type)
        records = query.all()

        return [
            ProvenanceLink(
                document_id=r.document_id,
                chunk_id=r.chunk_id,
                source_record_id=r.chunk_id or r.source_id or r.document_id,
                source_record_type="CHUNK" if r.chunk_id else "DOCUMENT",
                evidence_id=r.id,
                quoted_text=r.raw_quote or "",
                start_position=r.char_start,
                end_position=r.char_end,
            )
            for r in records
        ]
