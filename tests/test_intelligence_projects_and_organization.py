import pytest
from backend.app.models.context import Employee, Project, ProjectMembership
from backend.app.models.document import Document
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.intelligence.intelligence_service import IntelligenceService


def test_project_intelligence_profile_and_ownership(db_session):
    """Test project intelligence retrieves verified lead, status, and decisions."""
    emp = Employee(
        id="emp-lead-1",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex@company.com",
        department="Engineering",
    )
    prj = Project(
        id="prj-titan-id",
        project_code="PRJ-TITAN",
        canonical_name="Project Titan",
        status="ACTIVE",
        department="Engineering",
    )
    db_session.add_all([emp, prj])
    db_session.flush()

    mem = ProjectMembership(
        id="mem-lead-1",
        project_id=prj.id,
        employee_id=emp.id,
        role="LEAD",
    )
    db_session.add(mem)

    doc = Document(
        id="doc-prj-1",
        source_type="TXT",
        source_id="src-p1",
        title="Project Titan Overview",
        original_filename="titan.txt",
        file_size=100,
        content_hash="h_p1",
        raw_text="Titan project charter.",
        cleaned_text="Titan project charter.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    rec = KnowledgeRecord(
        id="rec-prj-dec-1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-titan-1",
        title="Titan Architecture Approved",
        description="Architecture approved by lead.",
        source_document_id=doc.id,
        project_id=prj.id,
    )
    db_session.add(rec)
    db_session.commit()

    service = IntelligenceService(db_session)
    resp = service.project_service.analyze_project("PRJ-TITAN")

    assert resp.project_code == "PRJ-TITAN"
    assert resp.canonical_name == "Project Titan"
    assert "Alex Morgan" in resp.ownership["lead"]
    assert len(resp.decisions) == 1
    assert "Titan Architecture Approved" in resp.decisions[0]


def test_organizational_intelligence_entity_profile(db_session):
    """Test organizational intelligence retrieves employee profile and project memberships."""
    emp = Employee(
        id="emp-alex-1",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex@company.com",
        department="Engineering",
        role_title="Staff Software Engineer",
    )
    prj = Project(
        id="prj-atlas-id",
        project_code="PRJ-ATLAS",
        canonical_name="Project Atlas",
        department="Engineering",
    )
    db_session.add_all([emp, prj])
    db_session.flush()

    mem = ProjectMembership(
        id="mem-atlas-1",
        project_id=prj.id,
        employee_id=emp.id,
        role="OWNER",
    )
    db_session.add(mem)
    db_session.commit()

    service = IntelligenceService(db_session)
    resp = service.org_service.analyze_entity("EMP001")

    assert resp.canonical_name == "Alex Morgan (EMP001)"
    assert "Staff Software Engineer" in resp.current_role_or_dept
    assert len(resp.ownerships) >= 1
    assert "Project Atlas" in resp.ownerships[0]
