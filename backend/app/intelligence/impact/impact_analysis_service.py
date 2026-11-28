from typing import List, Optional, Dict, Set
from collections import deque
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    GraphRelationshipType,
)
from backend.app.intelligence.enums import ImpactCategory
from backend.app.intelligence.schemas import (
    ImpactAnalysisResponse,
    ImpactItemDTO,
    CitationDTO,
)
from backend.app.intelligence.retrieval.knowledge_retrieval_service import KnowledgeRetrievalService
from backend.app.intelligence.exceptions import InsufficientEvidenceError


class ImpactAnalysisService:
    """
    Dedicated Impact Analysis Engine:
    Traverses the knowledge graph outward from a decision, entity, or change
    to discover direct, indirect, dependency, and project impacts with explainable paths.
    """

    def __init__(self, db: Session):
        self.db = db
        self.retrieval_service = KnowledgeRetrievalService(db)

    def analyze_impact(
        self,
        root_identifier: str,
        max_depth: int = 2,
        caller_role: str = "INTERNAL_USER",
    ) -> ImpactAnalysisResponse:
        """Performs bounded graph impact analysis starting from a root knowledge record."""
        # Find root record
        root = (
            self.db.query(KnowledgeRecord)
            .filter(
                or_(
                    KnowledgeRecord.id == root_identifier,
                    KnowledgeRecord.canonical_identifier == root_identifier,
                    KnowledgeRecord.title.ilike(f"%{root_identifier}%"),
                )
            )
            .first()
        )
        if not root:
            raise InsufficientEvidenceError(f"Root record '{root_identifier}' not found for impact analysis.")

        permitted_root = self.retrieval_service.access_service.filter_permitted_records([root], caller_role=caller_role)
        if not permitted_root:
            raise InsufficientEvidenceError(f"Access denied to root record '{root_identifier}'.")

        allowed_classes = self.retrieval_service.access_service.get_allowed_classifications(caller_role)

        visited: Set[str] = {root.id}
        queue = deque([(root.id, 0, [root.title])])

        impact_items: List[ImpactItemDTO] = []
        all_affected_records: List[KnowledgeRecord] = [root]

        while queue:
            curr_id, depth, path = queue.popleft()
            if depth >= max_depth:
                continue

            # Look up outward edges
            edges = (
                self.db.query(KnowledgeRelationship)
                .filter(KnowledgeRelationship.source_record_id == curr_id)
                .all()
            )

            for edge in edges:
                target_id = edge.target_record_id
                target_rec = (
                    self.db.query(KnowledgeRecord)
                    .filter(KnowledgeRecord.id == target_id)
                    .first()
                )
                if not target_rec or target_rec.classification not in allowed_classes:
                    continue

                new_depth = depth + 1
                new_path = path + [f"--[{edge.relationship_type}]-->", target_rec.title]

                # Determine impact category
                if target_rec.record_type == KnowledgeRecordType.DECISION.value:
                    cat = ImpactCategory.DECISION_IMPACT
                elif target_rec.project_id:
                    cat = ImpactCategory.PROJECT_IMPACT
                elif edge.relationship_type in [
                    GraphRelationshipType.ENTITY_DEPENDS_ON_ENTITY.value,
                    GraphRelationshipType.CLAIM_REFERENCES_DECISION.value,
                ]:
                    cat = ImpactCategory.DEPENDENCY_IMPACT
                elif new_depth == 1:
                    cat = ImpactCategory.DIRECT_IMPACT
                else:
                    cat = ImpactCategory.INDIRECT_IMPACT

                impact_items.append(
                    ImpactItemDTO(
                        affected_record_id=target_rec.id,
                        affected_record_title=target_rec.title,
                        affected_record_type=KnowledgeRecordType(target_rec.record_type),
                        impact_category=cat,
                        relationship_path=new_path,
                        confidence=edge.confidence,
                        explanation=f"Impact propagates via {edge.relationship_type} to {target_rec.title} ({target_rec.record_type}).",
                    )
                )
                all_affected_records.append(target_rec)

                if target_id not in visited:
                    visited.add(target_id)
                    queue.append((target_id, new_depth, new_path))

        citations = self.retrieval_service.retrieve_citations(all_affected_records, caller_role=caller_role)

        summary = (
            f"Impact analysis for '{root.title}' identified {len(impact_items)} "
            f"affected downstream records across a traversal depth of {max_depth}."
        )

        return ImpactAnalysisResponse(
            root_entity_id=root.id,
            root_entity_title=root.title,
            impact_summary=summary,
            impact_items=impact_items,
            evidence_citations=citations,
        )
