import pytest
from starlette.testclient import TestClient
from backend.app.models.document import Document
from backend.app.models.context import Employee, Project
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.knowledge_store.enums import KnowledgeRecordType, KnowledgeLifecycleStatus


def test_api_product_overview_and_endpoints(client: TestClient, db_session):
    """Test Layer 8 Product Experiences endpoints."""
    # Seed doc, project, employee, decision record
    doc = Document(
        id="doc-prod-1",
        source_type="TXT",
        source_id="src-prod-1",
        title="Engineering Strategy Q3",
        original_filename="strategy.txt",
        file_size=100,
        content_hash="h_prod_1",
        raw_text="The board approved $250,000 for Project Titan.",
        cleaned_text="The board approved $250,000 for Project Titan.",
        processing_status="COMPLETED",
    )
    prj = Project(
        id="prj-prod-1",
        project_code="PRJ-TITAN",
        canonical_name="Project Titan",
        status="ACTIVE",
    )
    emp = Employee(
        id="emp-prod-1",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex@company.com",
    )
    rec = KnowledgeRecord(
        id="rec-prod-dec-1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-prod-budget",
        title="Approve Titan Budget",
        description="Approved $250,000 for Project Titan.",
        source_document_id=doc.id,
        project_id=prj.id,
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
    )
    db_session.add_all([doc, prj, emp, rec])
    db_session.commit()

    # 1. Test GET /api/v1/product/overview
    res_ov = client.get("/api/v1/product/overview")
    assert res_ov.status_code == 200
    ov_data = res_ov.json()
    assert ov_data["metrics"]["total_documents"] >= 1
    assert ov_data["metrics"]["total_decisions"] >= 1
    assert ov_data["metrics"]["total_projects"] >= 1
    assert len(ov_data["activities"]) >= 1

    # 2. Test GET /api/v1/product/notifications
    res_notif = client.get("/api/v1/product/notifications")
    assert res_notif.status_code == 200
    notifs = res_notif.json()
    assert isinstance(notifs, list)

    # 3. Test Chat Conversations: create, list, post message
    res_conv = client.post("/api/v1/product/chat/conversations", json={"title": "Titan Query"})
    assert res_conv.status_code == 200
    conv_data = res_conv.json()
    cid = conv_data["conversation_id"]

    res_list = client.get("/api/v1/product/chat/conversations")
    assert res_list.status_code == 200
    assert len(res_list.json()) >= 1

    res_msg = client.post(
        f"/api/v1/product/chat/conversations/{cid}/messages",
        json={"content": "What was decided about the budget for Project Titan?"},
    )
    assert res_msg.status_code == 200
    msg_data = res_msg.json()
    assert msg_data["role"] == "assistant"
    assert len(msg_data["content"]) > 0
    assert msg_data["uncertainty_status"] is not None
