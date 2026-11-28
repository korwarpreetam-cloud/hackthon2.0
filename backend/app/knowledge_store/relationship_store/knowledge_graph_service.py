from typing import List, Dict, Set, Optional, Any
from collections import deque
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
)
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
from backend.app.knowledge_store.exceptions import KnowledgeCycleError


class KnowledgeGraphService:
    """
    Manages persistent organizational knowledge graph representation:
    Nodes (KnowledgeRecord) and Edges (KnowledgeRelationship).
    Supports indexed traversal, permission-aware node filtering, and acyclic cycle checks.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_neighbors(
        self,
        node_id: str,
        relationship_type: Optional[str] = None,
        direction: str = "BOTH",  # "OUT", "IN", "BOTH"
    ) -> List[KnowledgeRelationship]:
        """Returns immediate relationship edges for a given node."""
        query = self.db.query(KnowledgeRelationship)
        if direction == "OUT":
            query = query.filter(KnowledgeRelationship.source_record_id == node_id)
        elif direction == "IN":
            query = query.filter(KnowledgeRelationship.target_record_id == node_id)
        else:
            query = query.filter(
                or_(
                    KnowledgeRelationship.source_record_id == node_id,
                    KnowledgeRelationship.target_record_id == node_id,
                )
            )

        if relationship_type:
            query = query.filter(KnowledgeRelationship.relationship_type == relationship_type)

        return query.all()

    def traverse_subgraph(
        self,
        start_node_id: str,
        max_depth: int = 2,
        allowed_classifications: Optional[List[str]] = None,
    ) -> KnowledgeGraphViewDTO:
        """
        Traverses the graph outwards from `start_node_id` up to `max_depth`.
        Filters out any nodes whose classification is not in `allowed_classifications`.
        """
        if allowed_classifications is None:
            allowed_classifications = ["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]

        visited_nodes: Set[str] = set()
        visited_edges: Set[str] = set()

        nodes_dto: List[KnowledgeGraphNodeDTO] = []
        edges_dto: List[KnowledgeGraphEdgeDTO] = []

        queue = deque([(start_node_id, 0)])
        visited_nodes.add(start_node_id)

        # Load start node
        start_record = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == start_node_id).first()
        if not start_record:
            return KnowledgeGraphViewDTO(nodes=[], edges=[])

        if start_record.classification not in allowed_classifications:
            return KnowledgeGraphViewDTO(nodes=[], edges=[])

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

        while queue:
            curr_node_id, depth = queue.popleft()
            if depth >= max_depth:
                continue

            # Fetch edges connected to curr_node_id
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
                if not neighbor_record or neighbor_record.classification not in allowed_classifications:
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

    def check_acyclic_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: str,
    ) -> bool:
        """
        Verifies that adding edge (source_id -> target_id) does not create a cycle
        in relationship types where cycles are illegal (e.g. DECISION_SUPERSEDES_DECISION).
        Returns True if safe, raises KnowledgeCycleError if cycle detected.
        """
        # A cycle would occur if there is already a path from target_id -> source_id
        visited: Set[str] = set()
        queue = deque([target_id])

        while queue:
            curr = queue.popleft()
            if curr == source_id:
                raise KnowledgeCycleError(
                    f"Adding relationship {relationship_type} from {source_id} to {target_id} "
                    f"creates a prohibited directed cycle."
                )
            visited.add(curr)

            out_edges = (
                self.db.query(KnowledgeRelationship)
                .filter(
                    KnowledgeRelationship.source_record_id == curr,
                    KnowledgeRelationship.relationship_type == relationship_type,
                )
                .all()
            )
            for e in out_edges:
                if e.target_record_id not in visited:
                    queue.append(e.target_record_id)

        return True
