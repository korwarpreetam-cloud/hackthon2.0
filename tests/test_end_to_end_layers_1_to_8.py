import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, Project
from backend.app.context.context_service import context_service
from backend.app.extraction.extraction_service import extraction_service
from backend.app.normalization.normalization_service import NormalizationService
from backend.app.validation.validation_service import ValidationService
from backend.app.knowledge_store.knowledge_store_service import KnowledgeStoreService
from backend.app.product.product_service import ProductExperienceService
from backend.app.product.schemas import OverviewDashboardResponse


def test_full_pipeline_layers_1_to_8_end_to_end(client: TestClient, db_session: Session):
    """
    Complete end-to-end organizational memory & intelligence pipeline integration:
    Layer 1 (Ingestion) -> Layer 2 (Context) -> Layer 3 (Extraction)
    -> Layer 4 (Normalization) -> Layer 5 (Validation) -> Layer 6 (Knowledge Store)
    -> Layer 7 (Downstream Intelligence) -> Layer 8 (Product Experiences Dashboard, Chat & Notifications)
    """
    # Step 1: Pre-seed canonical employee & project
    emp = Employee(
        id="emp-l8-1",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex.morgan@company.com",
        department="Engineering",
    )
    prj = Project(
        id="prj-l8-1",
        project_code="PRJ-TITAN",
        canonical_name="Project Titan",
        status="ACTIVE",
    )
    db_session.add_all([emp, prj])
    db_session.flush()

    # Step 2: Layer 1 Document & Chunk Ingestion
    doc = Document(
        id="doc-e2e-l8-1",
        source_id="src-e2e-l8",
        title="Project Titan Board Resolution",
        original_filename="titan_l8.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=500,
        content_hash="sha256-hash-titan-l8",
        raw_text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        cleaned_text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    chunk = DocumentChunk(
        id="chunk-e2e-l8-1",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=0,
        text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        token_count=18,
    )
    db_session.add(chunk)
    db_session.commit()

    auth = {"sub": "EMP001", "role": "developer"}

    # Step 3: Layer 2 Context Preparation
    layer2_doc = context_service.process_document_context(
        db=db_session,
        document_id=doc.id,
        caller_auth=auth,
    )
    assert layer2_doc.document_id == doc.id

    # Step 4: Layer 3 AI Extraction
    extraction_output = extraction_service.process_document_extraction(
        db=db_session,
        document_id=doc.id,
        layer2_output=layer2_doc,
        caller_auth=auth,
    )
    assert extraction_output.document_id == doc.id

    # Step 5: Layer 4 Normalization and Entity Resolution
    norm_service = NormalizationService(db_session)
    layer4_output = norm_service.process_document(
        document_id=doc.id,
        extraction_output=extraction_output,
        caller_auth=auth,
    )
    assert layer4_output.document_id == doc.id

    # Step 6: Layer 5 Claim and Evidence Validation
    val_service = ValidationService(db_session)
    layer5_output = val_service.process_validation(
        document_id=doc.id,
        layer4_output=layer4_output,
    )
    assert layer5_output.document_id == doc.id

    # Step 7: Layer 6 Unified Organizational Knowledge Store Ingestion
    ks_service = KnowledgeStoreService(db_session)
    layer6_output = ks_service.ingest_validated_knowledge(layer5_output)
    assert len(layer6_output.records) > 0

    # Step 8: Layer 8 Product Experiences REST API Verification
    # 8a: Verify Overview Dashboard displays real database metrics
    resp_overview = client.get("/api/v1/product/overview")
    assert resp_overview.status_code == 200
    ov_data = resp_overview.json()
    assert ov_data["metrics"]["total_documents"] >= 1
    assert ov_data["metrics"]["total_knowledge_records"] >= 1
    assert ov_data["metrics"]["total_projects"] >= 1
    assert len(ov_data["activities"]) > 0

    # 8b: Verify Notifications endpoint
    resp_notif = client.get("/api/v1/product/notifications")
    assert resp_notif.status_code == 200
    assert isinstance(resp_notif.json(), list)

    # 8c: Verify Conversational AI Chat Session
    resp_conv = client.post("/api/v1/product/chat/conversations", json={"title": "Titan Inquiry"})
    assert resp_conv.status_code == 200
    cid = resp_conv.json()["conversation_id"]

    resp_chat = client.post(
        f"/api/v1/product/chat/conversations/{cid}/messages",
        json={"content": "What was decided about the budget for Project Titan?"},
    )
    assert resp_chat.status_code == 200
    chat_data = resp_chat.json()
    assert chat_data["role"] == "assistant"
    assert len(chat_data["content"]) > 0
    assert chat_data["uncertainty_status"] in ["CONFIDENTLY_SUPPORTED", "REQUIRES_HUMAN_REVIEW"]
    assert len(chat_data["evidence_citations"]) > 0

    # Verify provenance traces all the way back to Layer 1 Document
    for cit in chat_data["evidence_citations"]:
        assert cit["source_document_id"] == doc.id
        assert len(cit["quoted_text"]) > 0

    # 8d: Verify Single Page Application index is served by FastAPI
    resp_spa = client.get("/")
    assert resp_spa.status_code == 200
    assert "text/html" in resp_spa.headers.get("content-type", "")
    assert "The Missing Context" in resp_spa.text
