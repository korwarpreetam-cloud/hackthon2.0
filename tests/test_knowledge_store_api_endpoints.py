import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.validation.schemas import (
    Layer5ValidatedKnowledgeOutput,
    EvidenceVerificationRecord,
    ValidatedClaimRecord,
    ValidatedDecisionRecord,
    ValidatedEventRecord,
    ValidationConfidenceDimension,
    ValidationQualityMetric,
)
from backend.app.validation.enums import (
    EvidenceVerificationOutcome,
    ClaimValidationOutcome,
    ApprovalValidationOutcome,
    ValidationRunStatus,
)


@pytest.fixture
def api_layer5_output():
    doc_id = "doc-api-ks-1"
    ev1 = EvidenceVerificationRecord(
        evidence_id="ev_api_1",
        source_document_id=doc_id,
        quoted_text="Approved $1,000,000 for Project Apollo.",
        verification_status=EvidenceVerificationOutcome.VERIFIED_EXACT,
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Exact quote verified.",
    )
    claims = [
        ValidatedClaimRecord(
            validated_claim_id="vc-api-1",
            normalized_claim_id="claim-apollo-1",
            canonical_claim_text="Project Apollo budget is $1,000,000",
            validation_outcome=ClaimValidationOutcome.SUPPORTED,
            supporting_evidence_ids=["ev_api_1"],
            confidence_score=1.0,
            explanation="Approved in board meeting.",
        )
    ]
    decisions = [
        ValidatedDecisionRecord(
            validated_decision_id="vd-api-1",
            canonical_decision_id="dec-apollo-1",
            decision_title="Approved $1,000,000 for Project Apollo",
            stated_status="APPROVED_AS_STATED",
            approval_status=ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED,
            authority_status=ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED,
            approver_canonical_id="EMP001",
            decision_history_valid=True,
            cycle_detected=False,
            supporting_evidence_ids=["ev_api_1"],
            explanation="Approved by CTO.",
        )
    ]
    return Layer5ValidatedKnowledgeOutput(
        validation_run_id="val-run-api-1",
        document_id=doc_id,
        source_id="src-apollo",
        title="Apollo Charter",
        status=ValidationRunStatus.COMPLETED,
        evidence_verifications=[ev1],
        validated_claims=claims,
        validated_decisions=decisions,
        validated_events=[],
        contradiction_assessments=[],
        reliability_assessments=[],
        human_review_tasks=[],
        confidence_summary=ValidationConfidenceDimension(),
        quality_metrics=ValidationQualityMetric(total_claims_evaluated=1, decisions_evaluated=1),
        created_at=datetime.now(timezone.utc),
    )


def test_api_knowledge_store_full_workflow(client, db_session, api_layer5_output):
    """Test REST API ingestion, retrieval, search, graph, and integrity endpoints."""
    # Ensure doc exists
    doc = Document(
        id=api_layer5_output.document_id,
        source_type="TXT",
        source_id="src-apollo",
        title="Apollo Charter",
        original_filename="apollo.txt",
        file_size=500,
        content_hash="hash_apollo_api",
        raw_text="Approved $1,000,000 for Project Apollo.",
        cleaned_text="Approved $1,000,000 for Project Apollo.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    # 1. Ingest
    payload = api_layer5_output.model_dump(mode="json")
    resp_ingest = client.post("/api/v1/knowledge-store/ingest", json=payload)
    assert resp_ingest.status_code == 201
    data_ingest = resp_ingest.json()
    assert data_ingest["status"] == "COMPLETED"
    assert len(data_ingest["records"]) >= 2
    record_id = data_ingest["records"][0]["id"]

    # 2. List records
    resp_list = client.get("/api/v1/knowledge-store/records")
    assert resp_list.status_code == 200
    records = resp_list.json()
    assert len(records) >= 2

    # 3. Get single record
    resp_get = client.get(f"/api/v1/knowledge-store/records/{record_id}")
    assert resp_get.status_code == 200
    assert resp_get.json()["id"] == record_id

    # 4. Get record history
    resp_hist = client.get(f"/api/v1/knowledge-store/records/{record_id}/history")
    assert resp_hist.status_code == 200
    assert len(resp_hist.json()) >= 1

    # 5. Get record provenance
    resp_prov = client.get(f"/api/v1/knowledge-store/records/{record_id}/provenance")
    assert resp_prov.status_code == 200

    # 6. Graph subgraph
    resp_graph = client.get(f"/api/v1/knowledge-store/graph/{record_id}?max_depth=2")
    assert resp_graph.status_code == 200
    assert "nodes" in resp_graph.json()

    # 7. Search
    search_payload = {"query_text": "Apollo budget", "limit": 10, "offset": 0}
    resp_search = client.post("/api/v1/knowledge-store/search", json=search_payload)
    assert resp_search.status_code == 200
    assert resp_search.json()["total_results"] >= 1

    # 8. Check integrity
    resp_integ = client.get("/api/v1/knowledge-store/integrity")
    assert resp_integ.status_code == 200
    assert resp_integ.json()["is_consistent"] is True
