import pytest
from backend.app.models.document import Document
from backend.app.models.context import Employee, Project, ProjectMembership
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeEvidenceLink,
    KnowledgeRecordVersion,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    KnowledgeChangeType,
)


def test_api_intelligence_endpoints(client, db_session):
    """Test all Layer 7 FastAPI REST endpoints."""
    # 1. Seed document and knowledge records
    doc = Document(
        id="doc-api-intel-1",
        source_type="TXT",
        source_id="src-api-intel",
        title="Project Apollo Overview",
        original_filename="apollo.txt",
        file_size=100,
        content_hash="h_api_intel",
        raw_text="Approved $1,000,000 budget for Project Apollo.",
        cleaned_text="Approved $1,000,000 budget for Project Apollo.",
        processing_status="COMPLETED",
    )
    prj = Project(
        id="prj-apollo-id",
        project_code="PRJ-APOLLO",
        canonical_name="Project Apollo",
        status="ACTIVE",
    )
    emp = Employee(
        id="emp-apollo-lead",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex@apollo.internal",
    )
    db_session.add_all([doc, prj, emp])
    db_session.flush()

    mem = ProjectMembership(
        id="mem-apollo-1",
        project_id=prj.id,
        employee_id=emp.id,
        role="LEAD",
    )
    rec = KnowledgeRecord(
        id="rec-apollo-dec",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-apollo-budget",
        title="Approve Apollo Budget",
        description="Approved $1,000,000 for Project Apollo.",
        source_document_id=doc.id,
        project_id=prj.id,
    )
    db_session.add_all([mem, rec])
    db_session.flush()

    dec = KnowledgeDecision(
        knowledge_record_id=rec.id,
        canonical_decision_id="dec-apollo-budget",
        decision_action="APPROVE",
        stated_status="APPROVED_AS_STATED",
        approval_status="APPROVER_AUTHORITY_VERIFIED",
        authority_status="APPROVER_AUTHORITY_VERIFIED",
        approver_canonical_id="EMP001",
    )
    ev = KnowledgeEvidenceLink(
        id="ev-api-intel-1",
        knowledge_record_id=rec.id,
        evidence_id="ev_ap_1",
        source_document_id=doc.id,
        quoted_text="Approved $1,000,000 budget for Project Apollo.",
        verification_status="VERIFIED_EXACT",
    )
    ver = KnowledgeRecordVersion(
        knowledge_record_id=rec.id,
        version_number=1,
        change_type=KnowledgeChangeType.CREATED.value,
        change_reason="Initial approval",
        state_snapshot_json={"lifecycle_status": "ACTIVE"},
    )
    db_session.add_all([dec, ev, ver])
    db_session.commit()

    # Index record
    from backend.app.knowledge_store.indexing.search_index_service import KnowledgeSearchIndexService
    KnowledgeSearchIndexService(db_session).index_record(rec)
    db_session.commit()

    # 1. Test POST /api/v1/intelligence/query
    query_payload = {
        "query_text": "Who approved the budget for Project Apollo?",
        "project_id": "PRJ-APOLLO",
    }
    resp_query = client.post("/api/v1/intelligence/query", json=query_payload)
    assert resp_query.status_code == 200
    q_data = resp_query.json()
    assert q_data["interpreted_intent"] in ["APPROVAL_QUERY", "DECISION_QUERY"]
    assert "Alex Morgan" in q_data["answer"] or "EMP001" in q_data["answer"] or "Approve Apollo Budget" in q_data["answer"]

    # 2. Test GET /api/v1/intelligence/decisions/{id}
    resp_dec = client.get(f"/api/v1/intelligence/decisions/{rec.id}")
    assert resp_dec.status_code == 200
    assert resp_dec.json()["canonical_decision_id"] == "dec-apollo-budget"

    # 3. Test GET /api/v1/intelligence/projects/{id}
    resp_prj = client.get("/api/v1/intelligence/projects/PRJ-APOLLO")
    assert resp_prj.status_code == 200
    assert resp_prj.json()["project_code"] == "PRJ-APOLLO"

    # 4. Test GET /api/v1/intelligence/organization/entities/{id}
    resp_org = client.get("/api/v1/intelligence/organization/entities/EMP001")
    assert resp_org.status_code == 200
    assert "Alex Morgan" in resp_org.json()["canonical_name"]

    # 5. Test POST /api/v1/intelligence/impact/analyze
    resp_imp = client.post(f"/api/v1/intelligence/impact/analyze?root_identifier={rec.id}")
    assert resp_imp.status_code == 200
    assert resp_imp.json()["root_entity_id"] == rec.id

    # 6. Test GET /api/v1/intelligence/discover
    resp_disc = client.get("/api/v1/intelligence/discover")
    assert resp_disc.status_code == 200

    # 7. Test GET /api/v1/intelligence/health
    resp_health = client.get("/api/v1/intelligence/health")
    assert resp_health.status_code == 200
    assert resp_health.json()["status"] == "healthy"
