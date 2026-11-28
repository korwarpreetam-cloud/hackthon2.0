import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.extraction import ExtractedClaim, ExtractedEntityMention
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


def test_api_normalization_process_and_query_endpoints(api_client, db_session):
    """Test full API lifecycle: process document, fetch status, and query entities/claims."""
    # Seed document
    doc = Document(
        id="doc-api-norm-1",
        source_type="TXT",
        source_id="api_source",
        title="API Test Title",
        original_filename="api_test.txt",
        file_size=1024,
        content_hash="apihash12345",
        raw_text="Acme Corp supplied 50 laptops",
        cleaned_text="Acme Corp supplied 50 laptops",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.flush()

    # Seed extracted entity and claim
    ent = ExtractedEntityMention(
        id="ent-mention-1",
        document_id=doc.id,
        original_text="Acme Corp",
        entity_type="VENDOR",
        extraction_confidence=0.95,
    )
    claim = ExtractedClaim(
        id="claim-mention-1",
        document_id=doc.id,
        original_text="Acme Corp supplied 50 laptops",
        normalized_statement="Acme Corp supplied 50 laptops",
        subject_text="Acme Corp",
        predicate="supplied",
        object_text="50",
        extraction_confidence=0.92,
    )
    db_session.add(ent)
    db_session.add(claim)
    db_session.commit()

    # 1. POST process
    res_post = api_client.post(f"/api/v1/normalization/process/{doc.id}")
    assert res_post.status_code == 200
    data = res_post.json()
    assert data["document_id"] == doc.id
    assert data["status"] == "COMPLETED"
    assert len(data["canonical_entities"]) == 1
    assert len(data["normalized_claims"]) == 1

    # 2. GET status
    res_status = api_client.get(f"/api/v1/normalization/status/{doc.id}")
    assert res_status.status_code == 200
    assert res_status.json()["status"] == "COMPLETED"

    # 3. GET document output
    res_doc = api_client.get(f"/api/v1/normalization/documents/{doc.id}")
    assert res_doc.status_code == 200
    assert res_doc.json()["document_id"] == doc.id

    # 4. Query entities
    res_entities = api_client.get("/api/v1/normalization/entities?search=Acme")
    assert res_entities.status_code == 200
    assert len(res_entities.json()) >= 1
    entity_id = res_entities.json()[0]["id"]

    # 5. Query claims
    res_claims = api_client.get("/api/v1/normalization/claims?predicate=supplied")
    assert res_claims.status_code == 200
    assert len(res_claims.json()) >= 1
    claim_id = res_claims.json()[0]["id"]

    # 6. Query provenance
    res_prov = api_client.get(f"/api/v1/normalization/records/{entity_id}/provenance")
    assert res_prov.status_code == 200
    assert len(res_prov.json()) >= 1


def test_api_normalization_batch(api_client, db_session):
    """Test batch normalization endpoint."""
    doc1 = Document(
        id="doc-batch-1",
        source_type="TXT",
        source_id="src1",
        title="Doc 1",
        original_filename="doc1.txt",
        file_size=500,
        content_hash="hash1",
        raw_text="doc1 text",
        cleaned_text="doc1 text",
        processing_status="COMPLETED",
    )
    doc2 = Document(
        id="doc-batch-2",
        source_type="TXT",
        source_id="src2",
        title="Doc 2",
        original_filename="doc2.txt",
        file_size=500,
        content_hash="hash2",
        raw_text="doc2 text",
        cleaned_text="doc2 text",
        processing_status="COMPLETED",
    )
    db_session.add(doc1)
    db_session.add(doc2)
    db_session.commit()

    payload = {"document_ids": [doc1.id, doc2.id]}
    res = api_client.post("/api/v1/normalization/batch", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["total_processed"] == 2
    assert data["successful"] == 2


def test_api_normalization_denies_unauthorized_quarantine_access(api_client, db_session):
    """Test that unauthorized user is denied access to quarantined document."""
    from backend.app.api import deps

    doc = Document(
        id="doc-api-quarantined",
        source_type="TXT",
        source_id="secret_src",
        title="Secret Doc",
        original_filename="secret.txt",
        file_size=500,
        content_hash="secrethash",
        raw_text="secret text",
        cleaned_text="secret text",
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

    # Override caller auth to regular non-admin user
    def regular_user():
        return {"sub": "user-123", "email": "viewer@company.com", "roles": ["viewer"], "is_admin": False}

    app.dependency_overrides[deps.get_current_user_or_dev] = regular_user
    try:
        res = api_client.post(f"/api/v1/normalization/process/{doc.id}")
        assert res.status_code == 403
    finally:
        app.dependency_overrides.pop(deps.get_current_user_or_dev, None)
