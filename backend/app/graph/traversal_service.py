from collections import deque
from typing import List, Dict, Set, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
    RelationshipEvidenceLink,
    RelationshipReviewAudit,
)
from backend.app.models.security import UserAccount
from backend.app.security.permission_engine import PermissionEvaluationEngine
from backend.app.security.enums import AccessDecision
from backend.app.graph.schemas import (
    GraphNodeDTO,
    RelationshipDTO,
    EvidenceReferenceDTO,
    ReviewAuditDTO,
    GraphExploreResponse,
    GraphPathDTO,
    PathHopDTO,
    GraphPathsResponse,
)


class BoundedGraphTraversalService:
    """
    Enforces safe, bounded, permission-aware graph exploration & multi-hop pathing:
    - Max depth bounds (default 2, cap at 5)
    - Max returned nodes (cap at 100)
    - Cycle detection
    - Permission checks on each traversed node, relationship, and evidence
    """

    MAX_ABSOLUTE_DEPTH = 5
    MAX_ABSOLUTE_NODES = 100

    def __init__(self, db: Session):
        self.db = db
        self.permission_engine = PermissionEvaluationEngine(db)

    def _convert_node(self, rec: KnowledgeRecord) -> GraphNodeDTO:
        aliases = []
        attributes = {}
        if rec.entity_detail:
            aliases = rec.entity_detail.aliases or []
            attributes = rec.entity_detail.attributes_json or {}

        return GraphNodeDTO(
            id=rec.id,
            node_type=rec.record_type,
            canonical_identifier=rec.canonical_identifier,
            title=rec.title,
            description=rec.description,
            classification=rec.classification,
            lifecycle_status=rec.lifecycle_status,
            validation_status=rec.validation_status,
            project_id=rec.project_id,
            aliases=aliases,
            attributes=attributes,
            created_at=rec.created_at,
        )

    def _convert_rel(self, rel: KnowledgeRelationship) -> RelationshipDTO:
        ev_dtos = [
            EvidenceReferenceDTO(
                id=e.id,
                evidence_id=e.evidence_id,
                source_document_id=e.source_document_id,
                quoted_text=e.quoted_text,
                source_location=e.source_location,
                is_direct_evidence=e.is_direct_evidence,
                created_at=e.created_at,
            )
            for e in rel.evidence_links
        ]
        rev_dtos = [
            ReviewAuditDTO(
                id=r.id,
                relationship_id=r.relationship_id,
                action=r.action,
                actor_user_id=r.actor_user_id,
                actor_name=r.actor_name,
                previous_status=r.previous_status,
                new_status=r.new_status,
                review_notes=r.review_notes,
                created_at=r.created_at,
            )
            for r in rel.review_audits
        ]

        return RelationshipDTO(
            id=rel.id,
            source_record_id=rel.source_record_id,
            source_node_type=rel.source_node_type,
            target_record_id=rel.target_record_id,
            target_node_type=rel.target_node_type,
            relationship_type=rel.relationship_type,
            confidence=rel.confidence,
            lifecycle_status=rel.lifecycle_status,
            verification_status=rel.verification_status or "CANDIDATE",
            organization_id=rel.organization_id or "org-acme-corp",
            source_document_id=rel.source_document_id,
            source_document_version=rel.source_document_version or 1,
            exact_quote=rel.exact_quote,
            source_location=rel.source_location,
            evidence_classification=rel.evidence_classification or "INTERNAL",
            evidence_validation_status=rel.evidence_validation_status or "SUPPORTED",
            valid_from=rel.valid_from,
            valid_to=rel.valid_to,
            recorded_at=rel.recorded_at or rel.created_at,
            superseded_at=rel.superseded_at,
            confidence_score=rel.confidence_score or 0.8,
            validation_reason=rel.validation_reason,
            reviewed_by_user_id=rel.reviewed_by_user_id,
            reviewed_at=rel.reviewed_at,
            dispute_reason=rel.dispute_reason,
            classification=rel.classification or "INTERNAL",
            is_restricted=rel.is_restricted or False,
            creation_source=rel.creation_source or "AI_EXTRACTION",
            update_reason=rel.update_reason,
            created_at=rel.created_at,
            updated_at=rel.updated_at or rel.created_at,
            evidence_links=ev_dtos,
            review_audits=rev_dtos,
        )

    def explore_graph(
        self,
        start_node_id: Optional[str] = None,
        user: Optional[UserAccount] = None,
        depth: int = 2,
        rel_type_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> GraphExploreResponse:
        bounded_depth = min(max(1, depth), self.MAX_ABSOLUTE_DEPTH)

        # If no start_node_id, pick the first authorized root
        if not start_node_id:
            first_rec = self.db.query(KnowledgeRecord).first()
            if not first_rec:
                return GraphExploreResponse(nodes=[], relationships=[], total_nodes=0, total_relationships=0, depth=bounded_depth)
            start_node_id = first_rec.id

        from sqlalchemy import or_, and_
        start_record = (
            self.db.query(KnowledgeRecord)
            .filter(
                or_(
                    KnowledgeRecord.id == start_node_id,
                    KnowledgeRecord.id == f"rec-{start_node_id}",
                    KnowledgeRecord.canonical_identifier == start_node_id.upper(),
                    and_(KnowledgeRecord.project_id == start_node_id, KnowledgeRecord.record_type == "PROJECT"),
                )
            )
            .first()
        )
        if not start_record:
            return GraphExploreResponse(nodes=[], relationships=[], total_nodes=0, total_relationships=0, start_node_id=start_node_id, depth=bounded_depth)

        start_node_id = start_record.id

        # Authorization check on start node
        if user:
            dec, _ = self.permission_engine.evaluate_knowledge_record_access(user, start_record)
            if dec != AccessDecision.GRANTED:
                return GraphExploreResponse(nodes=[], relationships=[], total_nodes=0, total_relationships=0, start_node_id=start_node_id, depth=bounded_depth)

        visited_nodes: Set[str] = {start_node_id}
        visited_edges: Set[str] = set()

        nodes: List[GraphNodeDTO] = [self._convert_node(start_record)]
        relationships: List[RelationshipDTO] = []

        queue = deque([(start_node_id, 0)])

        while queue and len(nodes) < self.MAX_ABSOLUTE_NODES:
            curr_id, curr_d = queue.popleft()
            if curr_d >= bounded_depth:
                continue

            # Query connected edges
            query = self.db.query(KnowledgeRelationship).filter(
                or_(
                    KnowledgeRelationship.source_record_id == curr_id,
                    KnowledgeRelationship.target_record_id == curr_id,
                )
            )

            if rel_type_filter and rel_type_filter != "ALL":
                query = query.filter(KnowledgeRelationship.relationship_type == rel_type_filter)
            if status_filter and status_filter != "ALL":
                query = query.filter(KnowledgeRelationship.verification_status == status_filter)

            edges = query.all()

            for edge in edges:
                if edge.id in visited_edges:
                    continue

                neighbor_id = edge.target_record_id if edge.source_record_id == curr_id else edge.source_record_id
                neighbor = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == neighbor_id).first()
                if not neighbor:
                    continue

                # Permission check on relationship edge & neighbor node
                if user:
                    e_dec, _ = self.permission_engine.evaluate_resource_access(
                        user=user,
                        resource_org_id=edge.organization_id,
                        classification=edge.classification or "INTERNAL",
                        is_quarantined=edge.is_restricted,
                    )
                    if e_dec != AccessDecision.GRANTED:
                        continue
                    n_dec, _ = self.permission_engine.evaluate_knowledge_record_access(user, neighbor)
                    if n_dec != AccessDecision.GRANTED:
                        continue

                visited_edges.add(edge.id)
                relationships.append(self._convert_rel(edge))

                if neighbor_id not in visited_nodes:
                    visited_nodes.add(neighbor_id)
                    nodes.append(self._convert_node(neighbor))
                    queue.append((neighbor_id, curr_d + 1))

        return GraphExploreResponse(
            nodes=nodes,
            relationships=relationships,
            total_nodes=len(nodes),
            total_relationships=len(relationships),
            start_node_id=start_node_id,
            depth=bounded_depth,
        )

    def find_paths(
        self,
        start_node_id: str,
        end_node_id: str,
        user: Optional[UserAccount] = None,
        max_depth: int = 4,
    ) -> GraphPathsResponse:
        """
        Finds bounded evidence-backed paths between two nodes.
        Explains each hop with evidence quotes and confidence.
        """
        bounded_depth = min(max(1, max_depth), self.MAX_ABSOLUTE_DEPTH)

        start_record = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == start_node_id).first()
        end_record = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == end_node_id).first()

        if not start_record or not end_record:
            return GraphPathsResponse(paths=[], total_paths_found=0, search_depth=bounded_depth)

        if user:
            dec1, _ = self.permission_engine.evaluate_knowledge_record_access(user, start_record)
            dec2, _ = self.permission_engine.evaluate_knowledge_record_access(user, end_record)
            if dec1 != AccessDecision.GRANTED or dec2 != AccessDecision.GRANTED:
                return GraphPathsResponse(paths=[], total_paths_found=0, search_depth=bounded_depth)

        # BFS queue storing (current_node_id, path_hops_list, visited_nodes_set)
        queue = deque([(start_node_id, [], {start_node_id})])
        found_paths: List[GraphPathDTO] = []

        while queue and len(found_paths) < 10:
            curr_id, path_hops, visited = queue.popleft()

            if curr_id == end_node_id and path_hops:
                # Path found!
                overall_conf = 1.0
                all_verified = True
                for h in path_hops:
                    overall_conf *= h.relationship.confidence_score
                    if h.relationship.verification_status != "VERIFIED":
                        all_verified = False

                found_paths.append(
                    GraphPathDTO(
                        start_node_id=start_node_id,
                        end_node_id=end_node_id,
                        path_length=len(path_hops),
                        hops=path_hops,
                        overall_confidence=round(overall_conf, 2),
                        is_verified_path=all_verified,
                    )
                )
                continue

            if len(path_hops) >= bounded_depth:
                continue

            # Expand neighbors
            edges = (
                self.db.query(KnowledgeRelationship)
                .filter(
                    or_(
                        KnowledgeRelationship.source_record_id == curr_id,
                        KnowledgeRelationship.target_record_id == curr_id,
                    )
                )
                .all()
            )

            for edge in edges:
                neighbor_id = edge.target_record_id if edge.source_record_id == curr_id else edge.source_record_id
                if neighbor_id in visited:
                    continue  # Cycle prevention

                neighbor_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == neighbor_id).first()
                if not neighbor_rec:
                    continue

                if user:
                    e_dec, _ = self.permission_engine.evaluate_resource_access(
                        user=user,
                        resource_org_id=edge.organization_id,
                        classification=edge.classification or "INTERNAL",
                        is_quarantined=edge.is_restricted,
                    )
                    if e_dec != AccessDecision.GRANTED:
                        continue
                    n_dec, _ = self.permission_engine.evaluate_knowledge_record_access(user, neighbor_rec)
                    if n_dec != AccessDecision.GRANTED:
                        continue

                curr_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == curr_id).first()
                rel_dto = self._convert_rel(edge)

                evidence_summary = edge.exact_quote or "Inferred relationship without direct quote."
                hop = PathHopDTO(
                    source_node=self._convert_node(curr_rec),
                    relationship=rel_dto,
                    target_node=self._convert_node(neighbor_rec),
                    hop_index=len(path_hops) + 1,
                    evidence_summary=evidence_summary,
                )

                new_visited = set(visited)
                new_visited.add(neighbor_id)
                queue.append((neighbor_id, path_hops + [hop], new_visited))

        return GraphPathsResponse(
            paths=found_paths,
            total_paths_found=len(found_paths),
            search_depth=bounded_depth,
        )
