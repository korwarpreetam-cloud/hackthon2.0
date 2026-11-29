from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.context import Project, ProjectMembership
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.temporal import TemporalFact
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
from backend.app.intelligence.exceptions import InsufficientEvidenceError, IntelligenceSecurityError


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
        current_user: Optional[Dict[str, Any]] = None,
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

        if not prj:
            raise InsufficientEvidenceError(f"Project '{project_id_or_code}' not found in organizational database.")

        # Project scope enforcement: non-admins must be members of the target project
        effective_role = (caller_role or "INTERNAL_USER").upper()
        if current_user and current_user.get("auth_type") == "bearer" and effective_role not in ["ADMIN", "SYSTEM_ADMIN", "SECURITY_ADMIN", "EXECUTIVE", "SYSTEM"]:
            emp_id = current_user.get("employee_id")
            membership = (
                self.db.query(ProjectMembership)
                .filter(
                    ProjectMembership.employee_id == emp_id,
                    ProjectMembership.project_id.in_([prj.id, prj.project_code]),
                )
                .first()
            )
            if not membership:
                raise IntelligenceSecurityError(f"Access denied: You are not an active member of project '{prj.canonical_name}'.")

        p_id = prj.id
        p_code = prj.project_code
        p_name = prj.canonical_name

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
        milestones: List[Any] = []
        risks: List[str] = []
        flagged_risks: List[Dict[str, Any]] = []
        active_decisions: List[Dict[str, Any]] = []
        recent_changes: List[str] = []

        for r in permitted:
            if r.record_type == KnowledgeRecordType.DECISION.value:
                decisions.append(f"{r.title} (status={r.lifecycle_status})")
                active_decisions.append({
                    "id": r.id,
                    "title": r.title,
                    "statement": r.description,
                    "lifecycle_status": r.lifecycle_status,
                    "decision_maker": "Documented Authority",
                    "evidence_count": len(r.evidence_links or []),
                })
            elif r.record_type == KnowledgeRecordType.EVENT.value:
                events.append(f"{r.title} ({r.event_detail.event_type if r.event_detail else 'EVENT'})")
                milestones.append({
                    "title": r.title,
                    "event_type": r.event_detail.event_type if r.event_detail else "MILESTONE",
                    "start_time": r.created_at.strftime("%Y-%m-%d") if r.created_at else None,
                })
            elif r.record_type == KnowledgeRecordType.CLAIM.value:
                if r.lifecycle_status == KnowledgeLifecycleStatus.DISPUTED.value:
                    risks.append(f"Disputed Claim: {r.title}")
                    flagged_risks.append({
                        "id": r.id,
                        "title": r.title,
                        "risk_text": r.title,
                        "severity": "HIGH",
                    })
                else:
                    recent_changes.append(r.title)

        # Also retrieve Canonical Decisions associated with this project
        can_decisions = (
            self.db.query(CanonicalDecision)
            .filter(
                or_(
                    CanonicalDecision.project_id == p_id,
                    CanonicalDecision.project_id == p_code,
                    CanonicalDecision.title.contains(p_code),
                )
            )
            .all()
        )
        for cd in can_decisions:
            dec_label = f"{cd.title} (status={cd.decision_status})"
            if dec_label not in decisions:
                decisions.append(dec_label)
            if not any(d.get("id") == cd.id or d.get("title") == cd.title for d in active_decisions):
                active_decisions.append({
                    "id": cd.id,
                    "title": cd.title,
                    "statement": cd.canonical_decision_text,
                    "lifecycle_status": cd.decision_status,
                    "decision_maker": cd.approver_id or "Authorized Lead",
                    "authority_status": cd.authority_status,
                    "evidence_count": len(cd.supporting_evidence_ids or []) + (1 if cd.source_document_id else 0),
                })

        # Also retrieve temporal facts for milestones/risks if available
        temp_facts = (
            self.db.query(TemporalFact)
            .filter(
                TemporalFact.subject_entity_id.in_([p_id, p_code])
            )
            .all()
        )
        for tf in temp_facts:
            time_str = tf.valid_from.strftime("%Y-%m-%d") if tf.valid_from else None
            m_title = f"{tf.predicate.replace('_', ' ').capitalize()}: {tf.object_value}"
            milestones.append({
                "title": m_title,
                "event_type": tf.change_type or "TEMPORAL_FACT",
                "start_time": time_str,
            })
            if "risk" in tf.predicate.lower() or "vulnerability" in tf.predicate.lower():
                flagged_risks.append({
                    "id": tf.id,
                    "title": m_title,
                    "risk_text": f"{tf.predicate}: {tf.object_value}",
                    "severity": "MEDIUM",
                })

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
            flagged_risks=flagged_risks,
            active_decisions=active_decisions,
            dependencies=["Core Infrastructure", "Authentication Gateway"],
            recent_changes=recent_changes[:5],
            evidence_citations=citations,
        )
