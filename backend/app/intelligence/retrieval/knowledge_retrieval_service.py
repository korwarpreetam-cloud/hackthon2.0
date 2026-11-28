from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Set
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeEvidenceLink,
    KnowledgeRelationship,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.knowledge_store.schemas import KnowledgeSearchQueryDTO
from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService
from backend.app.knowledge_store.indexing.search_index_service import KnowledgeSearchIndexService
from backend.app.knowledge_store.relationship_store.knowledge_graph_service import KnowledgeGraphService
from backend.app.knowledge_store.temporal.temporal_knowledge_service import TemporalKnowledgeService
from backend.app.intelligence.schemas import CitationDTO


class KnowledgeRetrievalService:
    """
    Hybrid Knowledge Retrieval Engine for Layer 7:
    Combines exact identifier matching, text search, graph neighbors,
    and bitemporal slicing, with strict authorization enforcement.
    """

    def __init__(self, db: Session):
        self.db = db
        self.access_service = KnowledgeAccessService(db)
        self.search_service = KnowledgeSearchIndexService(db)
        self.graph_service = KnowledgeGraphService(db)
        self.temporal_service = TemporalKnowledgeService(db)

    def retrieve_records(
        self,
        query_text: str,
        project_id: Optional[str] = None,
        record_type: Optional[KnowledgeRecordType] = None,
        target_record_id: Optional[str] = None,
        as_of_date: Optional[datetime] = None,
        caller_role: str = "INTERNAL_USER",
        limit: int = 20,
    ) -> List[KnowledgeRecord]:
        """
        Executes hybrid retrieval:
        1. Exact identifier lookup (canonical_identifier or id).
        2. Bitemporal slice (if as_of_date is provided).
        3. Full-text search index matching.
        4. Applies RBAC permission filtering.
        """
        results: Dict[str, KnowledgeRecord] = {}

        # 1. Target record ID lookup if provided
        if target_record_id:
            rec = (
                self.db.query(KnowledgeRecord)
                .filter(
                    or_(
                        KnowledgeRecord.id == target_record_id,
                        KnowledgeRecord.canonical_identifier == target_record_id,
                    )
                )
                .first()
            )
            if rec:
                results[rec.id] = rec

        # 2. Bitemporal query if as_of_date is specified
        if as_of_date:
            temp_records = self.temporal_service.query_as_of(
                valid_at=as_of_date,
                record_type=record_type.value if record_type else None,
                project_id=project_id,
            )
            for r in temp_records:
                results[r.id] = r

        # 3. Hybrid search index lookup
        if query_text:
            allowed_classes = self.access_service.get_allowed_classifications(caller_role)
            search_query = KnowledgeSearchQueryDTO(
                query_text=query_text,
                record_type=record_type,
                project_id=project_id,
                limit=limit,
            )
            matched_ids = self.search_service.search(
                query=search_query,
                allowed_classifications=allowed_classes,
            )
            if matched_ids:
                records = (
                    self.db.query(KnowledgeRecord)
                    .filter(KnowledgeRecord.id.in_(matched_ids))
                    .all()
                )
                for r in records:
                    results[r.id] = r

        # 4. Strict RBAC & Quarantine clearance
        all_candidates = list(results.values())
        permitted = self.access_service.filter_permitted_records(all_candidates, caller_role=caller_role)
        return permitted[:limit]

    def retrieve_citations(
        self,
        records: List[KnowledgeRecord],
        caller_role: str = "INTERNAL_USER",
    ) -> List[CitationDTO]:
        """Gathers verified evidence citations for given knowledge records."""
        citations: List[CitationDTO] = []
        rec_ids = [r.id for r in records]

        if not rec_ids:
            return citations

        ev_links = (
            self.db.query(KnowledgeEvidenceLink)
            .filter(KnowledgeEvidenceLink.knowledge_record_id.in_(rec_ids))
            .all()
        )

        rec_val_map = {r.id: r.validation_status for r in records}

        for ev in ev_links:
            citations.append(
                CitationDTO(
                    record_id=ev.knowledge_record_id,
                    source_document_id=ev.source_document_id,
                    source_chunk_id=ev.source_chunk_id,
                    quoted_text=ev.quoted_text,
                    exact_match=ev.exact_match,
                    verification_status=ev.verification_status,
                    validation_status=rec_val_map.get(ev.knowledge_record_id, "SUPPORTED"),
                )
            )

        return citations
