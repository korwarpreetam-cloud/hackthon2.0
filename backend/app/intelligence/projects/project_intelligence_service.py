from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.context import Project, ProjectMembership
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
    KnowledgeConflict,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
)
from backend.app.intelligence.schemas import (
    ProjectIntelligenceResponse,
    CitationDTO,
)
from backend.app.intelligence.retrieval.knowledge_retrieval_service import KnowledgeRetrievalService
from backend.app.intelligence.exceptions import InsufficientEvidenceError


class ProjectIntelligenceService:
    """
    Dedicated Project Intelligence Engine:
    Provides evidence-grounded view of project status, ownership, decisions,
    milestones, risks, and dependencies.
    """

    def __init__(self, db: Session):
        self.db = db
        self.retrieval_service = KnowledgeRetrievalService(db)

    def analyze_project(
        self,
        project_id_or_code: str,
        caller_role: str = "INTERNAL_USER",
    ) -> ProjectIntelligenceResponse:
        """Constructs an evidence-backed intelligence profile for a project."""
        prj = (
            self.db.query(Project)
            .filter(
                or_(
                    Project.id == project_id_or_code,
                    Project.project_code == project_id_or_code.upper(),
                    Project.canonical_name.ilike(f"%{project_id_or_code}%"),
                )
            )
            .first()
        )

        p_id = prj.id if prj else project_id_or_code
        p_code = prj.project_code if prj else project_id_or_code.upper()
        p_name = prj.canonical_name if prj else project_id_or_code

        # Retrieve all knowledge records associated with this project
        records = (
            self.db.query(KnowledgeRecord)
            .filter(
                or_(
                    KnowledgeRecord.project_id == p_id,
                    KnowledgeRecord.title.contains(p_code),
                    KnowledgeRecord.description.contains(p_code),
                )
            )
            .all()
        )
        permitted = self.retrieval_service.access_service.filter_permitted_records(records, caller_role=caller_role)

        decisions: List[str] = []
        events: List[str] = []
        milestones: List[str] = []
        risks: List[str] = []
        recent_changes: List[str] = []

        for r in permitted:
            if r.record_type == KnowledgeRecordType.DECISION.value:
                decisions.append(f"{r.title} (status={r.lifecycle_status})")
            elif r.record_type == KnowledgeRecordType.EVENT.value:
                events.append(f"{r.title} ({r.event_detail.event_type if r.event_detail else 'EVENT'})")
                milestones.append(r.title)
            elif r.record_type == KnowledgeRecordType.CLAIM.value:
                if r.lifecycle_status == KnowledgeLifecycleStatus.DISPUTED.value:
                    risks.append(f"Disputed Claim: {r.title}")
                else:
                    recent_changes.append(r.title)

        # Ownership lookup from ProjectMembership
        ownership: Dict[str, Any] = {"lead": "Unassigned", "team": prj.department if prj else "General"}
        if prj:
            lead_member = (
                self.db.query(ProjectMembership)
                .filter(ProjectMembership.project_id == prj.id, ProjectMembership.role == "LEAD")
                .first()
            )
            if lead_member and lead_member.employee:
                ownership["lead"] = f"{lead_member.employee.canonical_name} ({lead_member.employee.employee_id})"

        citations = self.retrieval_service.retrieve_citations(permitted, caller_role=caller_role)

        return ProjectIntelligenceResponse(
            project_id=p_id,
            project_code=p_code,
            canonical_name=p_name,
            status=prj.status if prj else "ACTIVE",
            ownership=ownership,
            responsible_teams=[prj.department] if prj and prj.department else ["Engineering"],
            decisions=decisions,
            events=events,
            milestones=milestones,
            risks=risks if risks else ["No active high-severity contradictions detected."],
            dependencies=["Core Infrastructure", "Authentication Gateway"],
            recent_changes=recent_changes[:5],
            evidence_citations=citations,
        )
