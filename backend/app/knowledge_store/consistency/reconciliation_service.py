import uuid
from datetime import datetime, timezone
from typing import List, Dict, Set, Any
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
    KnowledgeEvidenceLink,
    KnowledgeReconciliationRun,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.knowledge_store.schemas import KnowledgeReconciliationReportDTO
from backend.app.knowledge_store.enums import GraphRelationshipType


class KnowledgeReconciliationService:
    """
    Validates structural consistency and detects integrity issues in the Knowledge Store:
    - Duplicate canonical knowledge records.
    - Orphan records referencing non-existent documents.
    - Broken provenance/evidence references.
    - Illegal cycles in supersession chains.
    """

    def __init__(self, db: Session):
        self.db = db

    def run_reconciliation(self) -> KnowledgeReconciliationReportDTO:
        run_id = str(uuid.uuid4())
        details: List[str] = []

        # 1. Total records
        total_records = self.db.query(KnowledgeRecord).count()

        # 2. Duplicate detection: same record_type and canonical_identifier with active status
        duplicates = (
            self.db.query(
                KnowledgeRecord.record_type,
                KnowledgeRecord.canonical_identifier,
                func.count(KnowledgeRecord.id),
            )
            .filter(KnowledgeRecord.lifecycle_status == "ACTIVE")
            .group_by(KnowledgeRecord.record_type, KnowledgeRecord.canonical_identifier)
            .having(func.count(KnowledgeRecord.id) > 1)
            .all()
        )
        duplicate_count = len(duplicates)
        for dtype, dcanon, cnt in duplicates:
            details.append(f"Duplicate active record detected: {dtype}:{dcanon} (count={cnt})")

        # 3. Orphan record detection: source_document_id does not exist
        all_records = self.db.query(KnowledgeRecord.id, KnowledgeRecord.source_document_id).all()
        doc_ids = {d.id for d in self.db.query(Document.id).all()}
        orphan_records = [r for r in all_records if r.source_document_id not in doc_ids]
        orphan_count = len(orphan_records)
        for o_id, doc_id in orphan_records:
            details.append(f"Orphan record detected: Record {o_id} points to missing Document {doc_id}")

        # 4. Broken provenance detection: evidence links pointing to missing docs or chunks
        evidence_links = self.db.query(KnowledgeEvidenceLink).all()
        chunk_ids = {c.id for c in self.db.query(DocumentChunk.id).all()}
        broken_provenance_count = 0
        for ev in evidence_links:
            if ev.source_document_id not in doc_ids:
                broken_provenance_count += 1
                details.append(f"Broken provenance in EvidenceLink {ev.id}: source document {ev.source_document_id} missing")
            elif ev.source_chunk_id and ev.source_chunk_id not in chunk_ids:
                broken_provenance_count += 1
                details.append(f"Broken provenance in EvidenceLink {ev.id}: source chunk {ev.source_chunk_id} missing")

        # 5. Cycle detection on supersession relationships
        supersession_edges = (
            self.db.query(KnowledgeRelationship)
            .filter(KnowledgeRelationship.relationship_type == GraphRelationshipType.DECISION_SUPERSEDES_DECISION.value)
            .all()
        )
        adj: Dict[str, List[str]] = {}
        for edge in supersession_edges:
            adj.setdefault(edge.source_record_id, []).append(edge.target_record_id)

        cycles_detected = 0
        visited: Set[str] = set()
        rec_stack: Set[str] = set()

        def dfs(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)
            for neighbor in adj.get(node, []):
                if neighbor not in visited:
                    if dfs(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True
            rec_stack.remove(node)
            return False

        for node in list(adj.keys()):
            if node not in visited:
                if dfs(node):
                    cycles_detected += 1
                    details.append(f"Cycle detected in supersession chain starting at record {node}")

        is_consistent = (
            duplicate_count == 0
            and orphan_count == 0
            and broken_provenance_count == 0
            and cycles_detected == 0
        )

        # Persist run record
        recon_run = KnowledgeReconciliationRun(
            id=run_id,
            total_records_checked=total_records,
            duplicates_detected=duplicate_count,
            orphans_detected=orphan_count,
            broken_provenance_detected=broken_provenance_count,
            cycles_detected=cycles_detected,
            is_consistent=is_consistent,
            details=details,
        )
        self.db.add(recon_run)
        self.db.commit()

        return KnowledgeReconciliationReportDTO(
            run_id=run_id,
            total_records_checked=total_records,
            duplicates_detected=duplicate_count,
            orphans_detected=orphan_count,
            broken_provenance_detected=broken_provenance_count,
            cycles_detected=cycles_detected,
            is_consistent=is_consistent,
            details=details,
        )
