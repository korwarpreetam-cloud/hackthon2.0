import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.validation import HumanReviewTask
from backend.app.core.database import get_db


@pytest.fixture
def api_client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_api_validation_process_and_query_endpoints(api_client, db_session):
    """Test full API lifecycle for Layer 5 validation."""
    doc = Document(
        id="doc-api-val-1",
        source_type="TXT",
        source_id="api_src",
        title="API Validation Doc",
        original_filename="api_val.txt",
        file_size=500,
        content_hash="hash_api_val",
        raw_text="The committee approved the project roadmap for 2025.",
        cleaned_text="The committee approved the project roadmap for 2025.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    # 1. POST process
    res_post = api_client.post(f"/api/v1/validation/process/{doc.id}")
    assert res_post.status_code == 200
    data = res_post.json()
    assert data["document_id"] == doc.id
    assert data["status"] == "COMPLETED"

    # 2. GET status
    res_status = api_client.get(f"/api/v1/validation/status/{doc.id}")
    assert res_status.status_code == 200
    assert res_status.json()["status"] == "COMPLETED"

    # 3. GET document output
    res_doc = api_client.get(f"/api/v1/validation/documents/{doc.id}")
    assert res_doc.status_code == 200
    assert res_doc.json()["document_id"] == doc.id

    # 4. Query claims
    res_claims = api_client.get("/api/v1/validation/claims")
    assert res_claims.status_code == 200

    # 5. Query decisions
    res_dec = api_client.get("/api/v1/validation/decisions")
    assert res_dec.status_code == 200

    # 6. Query evidence
    res_ev = api_client.get("/api/v1/validation/evidence")
    assert res_ev.status_code == 200


def test_api_validation_review_task_workflow(api_client, db_session):
    """Test assigning and resolving human review tasks via REST API."""
    task = HumanReviewTask(
        id="rev-test-1",
        target_record_id="target-123",
        target_record_type="CONTRADICTION",
        reason="Conflicting budget figures",
        priority="HIGH",
        status="PENDING",
    )
    db_session.add(task)
    db_session.commit()

    # 1. Query review queue
    res_queue = api_client.get("/api/v1/validation/review-queue?status=PENDING")
    assert res_queue.status_code == 200
    assert len(res_queue.json()) >= 1

    # 2. Assign review task
    res_assign = api_client.post(
        f"/api/v1/validation/review/{task.id}/assign",
        json={"reviewer_id": "emp-reviewer-1"},
    )
    assert res_assign.status_code == 200
    assert res_assign.json()["status"] == "ASSIGNED"

    # 3. Resolve review task
    res_resolve = api_client.post(
        f"/api/v1/validation/review/{task.id}/resolve",
        json={"resolution_decision": "CONFIRMED_BUDGET", "comments": "Resolved by CFO confirmation."},
    )
    assert res_resolve.status_code == 200
    assert res_resolve.json()["status"] == "RESOLVED"


def test_api_validation_denies_unauthorized_quarantine_access(api_client, db_session):
    """Test that unauthorized user is denied access (HTTP 403) on quarantined document."""
    from backend.app.api import deps

    doc = Document(
        id="doc-api-val-quarantine",
        source_type="TXT",
        source_id="secret_src",
        title="Quarantined Doc",
        original_filename="secret.txt",
        file_size=500,
        content_hash="hash_quarantine_val",
        raw_text="Confidential content",
        cleaned_text="Confidential content",
        processing_status="COMPLETED",
    )
    policy = DocumentAccessPolicy(
        document_id=doc.id,
        is_quarantined=True,
        classification="CONFIDENTIAL",
    )
    db_session.add(doc)
    db_session.add(policy)
    db_session.commit()

    def regular_user():
        return {"sub": "user-456", "email": "viewer@company.com", "roles": ["viewer"], "is_admin": False}

    app.dependency_overrides[deps.get_current_user_or_dev] = regular_user
    try:
        res = api_client.post(f"/api/v1/validation/process/{doc.id}")
        assert res.status_code == 403
    finally:
        app.dependency_overrides.pop(deps.get_current_user_or_dev, None)
