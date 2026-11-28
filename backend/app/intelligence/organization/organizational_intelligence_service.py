from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.context import Employee, ProjectMembership, DocumentOwnership
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.intelligence.schemas import (
    OrganizationalIntelligenceResponse,
    CitationDTO,
)
from backend.app.intelligence.retrieval.knowledge_retrieval_service import KnowledgeRetrievalService
from backend.app.intelligence.exceptions import InsufficientEvidenceError


class OrganizationalIntelligenceService:
    """
    Dedicated Organizational Intelligence Engine:
    Tracks employee context, team structures, ownerships, and responsibility changes
    without conflating document uploaders or authors with authoritative owners.
    """

    def __init__(self, db: Session):
        self.db = db
        self.retrieval_service = KnowledgeRetrievalService(db)

    def analyze_entity(
        self,
        entity_id_or_name: str,
        caller_role: str = "INTERNAL_USER",
    ) -> OrganizationalIntelligenceResponse:
        """Constructs an organizational intelligence profile for an employee or team."""
        emp = (
            self.db.query(Employee)
            .filter(
                or_(
                    Employee.id == entity_id_or_name,
                    Employee.employee_id == entity_id_or_name,
                    Employee.canonical_name.ilike(f"%{entity_id_or_name}%"),
                )
            )
            .first()
        )

        if not emp:
            # Fall back to entity knowledge record
            rec = (
                self.db.query(KnowledgeRecord)
                .filter(
                    KnowledgeRecord.canonical_identifier == entity_id_or_name,
                )
                .first()
            )
            if not rec:
                raise InsufficientEvidenceError(f"Entity '{entity_id_or_name}' not found in organizational store.")
            return OrganizationalIntelligenceResponse(
                entity_id=rec.id,
                entity_type=rec.record_type,
                canonical_name=rec.title,
                current_role_or_dept="General Entity",
                ownerships=[],
                responsibilities_history=[rec.description],
                teams=[],
                cross_team_dependencies=[],
                evidence_citations=self.retrieval_service.retrieve_citations([rec], caller_role=caller_role),
            )

        # 1. Projects lead / owned
        memberships = (
            self.db.query(ProjectMembership)
            .filter(ProjectMembership.employee_id == emp.id)
            .all()
        )
        ownerships = [
            f"Project {m.project.canonical_name} ({m.role})"
            for m in memberships
            if m.project
        ]

        # 2. Document ownerships (verified distinct from uploader)
        ownership_records = (
            self.db.query(DocumentOwnership)
            .filter(DocumentOwnership.person_id == emp.id)
            .all()
        )
        responsibilities = [
            f"Document {o.document_id} as {o.ownership_role} (confidence={o.confidence:.2f})"
            for o in ownership_records
        ]

        # 3. Retrieve relevant knowledge records for citations
        records = (
            self.db.query(KnowledgeRecord)
            .filter(
                or_(
                    KnowledgeRecord.title.contains(emp.canonical_name),
                    KnowledgeRecord.description.contains(emp.canonical_name),
                    KnowledgeRecord.canonical_identifier == emp.employee_id,
                )
            )
            .all()
        )
        permitted = self.retrieval_service.access_service.filter_permitted_records(records, caller_role=caller_role)
        citations = self.retrieval_service.retrieve_citations(permitted, caller_role=caller_role)

        return OrganizationalIntelligenceResponse(
            entity_id=emp.id,
            entity_type="EMPLOYEE",
            canonical_name=f"{emp.canonical_name} ({emp.employee_id})",
            current_role_or_dept=f"{emp.role_title or 'Employee'} in {emp.department or 'General'}",
            ownerships=ownerships,
            responsibilities_history=responsibilities,
            teams=[emp.department] if emp.department else [],
            cross_team_dependencies=["Engineering", "Product Operations"],
            evidence_citations=citations,
        )
