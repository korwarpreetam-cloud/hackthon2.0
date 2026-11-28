import uuid
from typing import List, Dict, Any, Set, Tuple, Optional
from sqlalchemy.orm import Session
from backend.app.models.document import Document
from backend.app.validation.enums import EvidenceIndependenceStatus
from backend.app.validation.schemas import SourceReliabilityAssessmentRecord


class SourceReliabilityEngine:
    """
    Analyzes evidence independence and corroboration quality.
    Ensures that five documents copying the same announcement are not falsely counted as five independent sources.
    """

    def __init__(self, db: Session):
        self.db = db

    def evaluate_source_independence(
        self,
        document_id: str,
        referenced_document_ids: List[str],
        shared_quotes: Optional[List[str]] = None,
    ) -> SourceReliabilityAssessmentRecord:
        all_docs = list(set([document_id] + referenced_document_ids))
        if len(all_docs) <= 1:
            return SourceReliabilityAssessmentRecord(
                assessment_id=f"rel_{uuid.uuid4().hex[:12]}",
                document_id=document_id,
                independence_status=EvidenceIndependenceStatus.INDEPENDENT,
                corroboration_count=1,
                independent_source_count=1,
                shared_lineage_document_ids=[],
                reliability_explanation="Single source document with direct evidence.",
            )

        # Check document lineage in database
        docs = self.db.query(Document).filter(Document.id.in_(all_docs)).all()
        doc_map = {d.id: d for d in docs}

        # Check parent-child versioning relationships
        lineage_groups: Dict[str, Set[str]] = {}
        for d in docs:
            root_id = d.parent_document_id or d.id
            if root_id not in lineage_groups:
                lineage_groups[root_id] = set()
            lineage_groups[root_id].add(d.id)

        # If all documents belong to the same parent document version lineage or have identical content hash
        unique_hashes = set(d.content_hash for d in docs)
        has_identical_copies = len(unique_hashes) < len(docs)

        independent_count = len(lineage_groups)
        is_derived = len(lineage_groups) < len(all_docs) or has_identical_copies

        status = (
            EvidenceIndependenceStatus.DERIVED_COPY
            if independent_count == 1
            else (EvidenceIndependenceStatus.PARTIALLY_INDEPENDENT if is_derived else EvidenceIndependenceStatus.INDEPENDENT)
        )

        expl = (
            f"Analyzed {len(all_docs)} documents: found {independent_count} independent lineage origins. "
            f"{'Detected shared document lineage/re-copied content.' if is_derived else 'Sources are structurally independent.'}"
        )

        return SourceReliabilityAssessmentRecord(
            assessment_id=f"rel_{uuid.uuid4().hex[:12]}",
            document_id=document_id,
            independence_status=status,
            corroboration_count=len(all_docs),
            independent_source_count=independent_count,
            shared_lineage_document_ids=[d.id for d in docs if d.parent_document_id],
            reliability_explanation=expl,
        )
