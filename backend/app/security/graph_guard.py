from typing import List, Dict, Set, Optional, Any
from collections import deque
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeRelationship
from backend.app.models.security import UserAccount
from backend.app.knowledge_store.schemas import (
    KnowledgeGraphNodeDTO,
    KnowledgeGraphEdgeDTO,
    KnowledgeGraphViewDTO,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.security.permission_engine import PermissionEvaluationEngine
from backend.app.security.audit_service import SecurityAuditService
from backend.app.security.enums import SecurityAction, AccessDecision


class PermissionAwareGraphService:
    """
    Guarantees authorization-safe graph traversal:
    - Evaluates starting node access.
    - Evaluates access at every hop for intermediate nodes and relationships.
    - Prunes unauthorized paths and suppresses confidential node discovery.
    - Prevents leaking confidential entity presence through aggregate counts.
    """

    def __init__(self, db: Session):
        self.db = db
        self.permission_engine = PermissionEvaluationEngine(db)
        self.audit_service = SecurityAuditService(db)

    def traverse_subgraph_permission_aware(
        self,
        start_node_id: str,
        user: Optional[UserAccount],
        max_depth: int = 2,
    ) -> KnowledgeGraphViewDTO:
        if not user:
            return KnowledgeGraphViewDTO(nodes=[], edges=[])

        # 1. Evaluate start node
        start_record = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == start_node_id).first()
        if not start_record:
            return KnowledgeGraphViewDTO(nodes=[], edges=[])

        start_decision, reason = self.permission_engine.evaluate_knowledge_record_access(user, start_record)
        if start_decision != AccessDecision.GRANTED:
            self.audit_service.log_event(
                actor=user,
                action=SecurityAction.GRAPH_DENIED,
                resource_type="GRAPH_START_NODE",
                resource_id=start_node_id,
                resource_classification=start_record.classification,
                decision=AccessDecision.DENIED,
                reason=reason,
            )
            return KnowledgeGraphViewDTO(nodes=[], edges=[])

        # Log authorized graph traversal attempt
        self.audit_service.log_event(
            actor=user,
            action=SecurityAction.GRAPH_TRAVERSAL,
            resource_type="GRAPH_START_NODE",
            resource_id=start_node_id,
            resource_classification=start_record.classification,
            decision=AccessDecision.GRANTED,
        )

        visited_nodes: Set[str] = set()
        visited_edges: Set[str] = set()
        nodes_dto: List[KnowledgeGraphNodeDTO] = []
        edges_dto: List[KnowledgeGraphEdgeDTO] = []

        visited_nodes.add(start_node_id)
        nodes_dto.append(
            KnowledgeGraphNodeDTO(
                node_id=start_record.id,
                node_type=KnowledgeRecordType(start_record.record_type),
                canonical_identifier=start_record.canonical_identifier,
                label=start_record.title,
                lifecycle_status=KnowledgeLifecycleStatus(start_record.lifecycle_status),
                validation_status=KnowledgeValidationStatus(start_record.validation_status),
                classification=start_record.classification,
            )
        )

        queue = deque([(start_node_id, 0)])

        while queue:
            curr_node_id, depth = queue.popleft()
            if depth >= max_depth:
                continue

            edges = (
                self.db.query(KnowledgeRelationship)
                .filter(
                    or_(
                        KnowledgeRelationship.source_record_id == curr_node_id,
                        KnowledgeRelationship.target_record_id == curr_node_id,
                    )
                )
                .all()
            )

            for edge in edges:
                if edge.id in visited_edges:
                    continue

                neighbor_id = (
                    edge.target_record_id
                    if edge.source_record_id == curr_node_id
                    else edge.source_record_id
                )

                # Check neighbor record
                neighbor_record = (
                    self.db.query(KnowledgeRecord)
                    .filter(KnowledgeRecord.id == neighbor_id)
                    .first()
                )
                if not neighbor_record:
                    continue

                # Granular permission check on neighbor node
                neighbor_decision, _ = self.permission_engine.evaluate_knowledge_record_access(user, neighbor_record)
                if neighbor_decision != AccessDecision.GRANTED:
                    # Silently prune unauthorized neighbor; do NOT reveal its existence or relationship
                    continue

                visited_edges.add(edge.id)
                edges_dto.append(
                    KnowledgeGraphEdgeDTO(
                        relationship_id=edge.id,
                        source_node_id=edge.source_record_id,
                        target_node_id=edge.target_record_id,
                        relationship_type=edge.relationship_type,
                        confidence=edge.confidence,
                        effective_from=edge.effective_from,
                        effective_to=edge.effective_to,
                    )
                )

                if neighbor_id not in visited_nodes:
                    visited_nodes.add(neighbor_id)
                    nodes_dto.append(
                        KnowledgeGraphNodeDTO(
                            node_id=neighbor_record.id,
                            node_type=KnowledgeRecordType(neighbor_record.record_type),
                            canonical_identifier=neighbor_record.canonical_identifier,
                            label=neighbor_record.title,
                            lifecycle_status=KnowledgeLifecycleStatus(neighbor_record.lifecycle_status),
                            validation_status=KnowledgeValidationStatus(neighbor_record.validation_status),
                            classification=neighbor_record.classification,
                        )
                    )
                    queue.append((neighbor_id, depth + 1))

        return KnowledgeGraphViewDTO(nodes=nodes_dto, edges=edges_dto)
