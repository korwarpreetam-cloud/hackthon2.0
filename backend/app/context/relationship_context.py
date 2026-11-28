import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.context import (
    RecordRelationship,
    EmployeeMention,
    ProjectMention,
    DocumentOwnership,
    Project,
)
from backend.app.models.document import Document
from backend.app.context.schemas import RelationshipType, RelationshipStatus, ResolutionStatus
from backend.app.context.confidence import thresholds


class RelationshipContextResolver:
    """
    Relationship Context Resolver.
    Identifies verifiable organizational relationships based on:
    - Version lineage (SUBSEQUENT_VERSION_OF)
    - Ownership assignments (AUTHORED_BY, OWNED_BY, UPLOADED_BY)
    - Resolved project associations (BELONGS_TO_PROJECT)
    - Resolved entity mentions (MENTIONS_EMPLOYEE, MENTIONS_PROJECT)
    Distinguishes CONFIRMED vs CANDIDATE. Avoids duplicate relationships.
    """

    def resolve_document_relationships(
        self,
        db: Session,
        document: Document,
        ownerships: List[DocumentOwnership],
        employee_mentions: List[EmployeeMention],
        project_mentions: List[ProjectMention],
    ) -> List[RecordRelationship]:
        relationships: List[RecordRelationship] = []
        seen_edges = set()  # (source_id, target_id, rel_type)

        def add_rel(
            src_id: str,
            src_type: str,
            tgt_id: str,
            tgt_type: str,
            rel_type: RelationshipType,
            status: RelationshipStatus,
            conf: float,
            method: str,
            ev: Dict[str, Any],
            chunk_id: Optional[str] = None,
        ):
            edge_key = (src_id, tgt_id, rel_type.value)
            if edge_key in seen_edges:
                return
            seen_edges.add(edge_key)

            relationships.append(
                RecordRelationship(
                    id=str(uuid.uuid4()),
                    source_record_id=src_id,
                    source_record_type=src_type,
                    target_record_id=tgt_id,
                    target_record_type=tgt_type,
                    relationship_type=rel_type.value,
                    source_document_id=document.id,
                    source_chunk_id=chunk_id,
                    evidence=ev,
                    confidence=conf,
                    resolution_method=method,
                    resolution_status=status.value,
                    created_at=datetime.now(timezone.utc),
                )
            )

        # 1. Version Lineage Relationship (SUBSEQUENT_VERSION_OF)
        if document.parent_document_id:
            add_rel(
                src_id=document.id,
                src_type="DOCUMENT",
                tgt_id=document.parent_document_id,
                tgt_type="DOCUMENT",
                rel_type=RelationshipType.SUBSEQUENT_VERSION_OF,
                status=RelationshipStatus.CONFIRMED,
                conf=1.0,
                method="VERSION_LINEAGE_EXACT",
                ev={"parent_document_id": document.parent_document_id, "version_number": document.version_number},
            )

        # 2. Ownership Relationships (AUTHORED_BY, OWNED_BY, UPLOADED_BY, RESPONSIBLE_FOR)
        for own in ownerships:
            if own.person_id:
                rel_type = RelationshipType.OWNED_BY
                if own.ownership_role == "AUTHOR":
                    rel_type = RelationshipType.AUTHORED_BY
                elif own.ownership_role == "UPLOADER":
                    rel_type = RelationshipType.UPLOADED_BY

                rel_status = (
                    RelationshipStatus.CONFIRMED
                    if own.resolution_status == ResolutionStatus.RESOLVED.value
                    else RelationshipStatus.CANDIDATE
                )

                add_rel(
                    src_id=document.id,
                    src_type="DOCUMENT",
                    tgt_id=own.person_id,
                    tgt_type="EMPLOYEE",
                    rel_type=rel_type,
                    status=rel_status,
                    conf=own.confidence,
                    method=f"OWNERSHIP_{own.ownership_role}",
                    ev=own.evidence or {},
                    chunk_id=own.chunk_id,
                )

        # 3. Project Associations (BELONGS_TO_PROJECT)
        for pm in project_mentions:
            if pm.project_id:
                rel_status = (
                    RelationshipStatus.CONFIRMED
                    if pm.resolution_status == ResolutionStatus.RESOLVED.value
                    else RelationshipStatus.CANDIDATE
                )

                add_rel(
                    src_id=document.id,
                    src_type="DOCUMENT",
                    tgt_id=pm.project_id,
                    tgt_type="PROJECT",
                    rel_type=RelationshipType.BELONGS_TO_PROJECT,
                    status=rel_status,
                    conf=pm.confidence,
                    method=pm.resolution_method,
                    ev=pm.evidence or {},
                    chunk_id=pm.chunk_id,
                )

        # 4. Verified Employee Mentions (MENTIONS_EMPLOYEE)
        for em in employee_mentions:
            if em.employee_id:
                rel_status = (
                    RelationshipStatus.CONFIRMED
                    if em.resolution_status == ResolutionStatus.RESOLVED.value
                    else RelationshipStatus.CANDIDATE
                )

                add_rel(
                    src_id=document.id,
                    src_type="DOCUMENT",
                    tgt_id=em.employee_id,
                    tgt_type="EMPLOYEE",
                    rel_type=RelationshipType.MENTIONS_EMPLOYEE,
                    status=rel_status,
                    conf=em.confidence,
                    method=em.resolution_method,
                    ev=em.evidence or {},
                    chunk_id=em.chunk_id,
                )

        return relationships


relationship_resolver = RelationshipContextResolver()
