import pytest
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, Project
from backend.app.context.context_service import context_service
from backend.app.extraction.extraction_service import extraction_service
from backend.app.normalization.normalization_service import NormalizationService
from backend.app.validation.validation_service import ValidationService
from backend.app.knowledge_store.knowledge_store_service import KnowledgeStoreService
from backend.app.intelligence.intelligence_service import IntelligenceService
from backend.app.intelligence.schemas import IntelligenceQueryRequest
from backend.app.intelligence.enums import UncertaintyStatus


def test_full_pipeline_layers_1_to_7_end_to_end(db_session: Session):
    """
    Complete end-to-end organizational memory & intelligence pipeline integration:
    Layer 1 (Ingestion) -> Layer 2 (Context) -> Layer 3 (Extraction)
    -> Layer 4 (Normalization) -> Layer 5 (Validation) -> Layer 6 (Knowledge Store)
    -> Layer 7 (Downstream Intelligence Services Query & Grounded Answering)
    """
    # Step 1: Pre-seed canonical employee & project
    emp = Employee(
        id="emp-l7-1",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex.morgan@company.com",
        department="Engineering",
    )
    prj = Project(
        id="prj-l7-1",
        project_code="PRJ-TITAN",
        canonical_name="Project Titan",
    )
    db_session.add_all([emp, prj])
    db_session.flush()

    # Step 2: Layer 1 Document & Chunk Ingestion
    doc = Document(
        id="doc-e2e-l7-1",
        source_id="src-e2e-l7",
        title="Project Titan Board Resolution",
        original_filename="titan_l7.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=500,
        content_hash="sha256-hash-titan-l7",
        raw_text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        cleaned_text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    chunk = DocumentChunk(
        id="chunk-e2e-l7-1",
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
    layer3_doc = context_service.process_document_context(
        db=db_session,
        document_id=doc.id,
        caller_auth=auth,
    )
    assert layer3_doc.document_id == doc.id

    # Step 4: Layer 3 AI Extraction (Deterministic Mock LLM Provider)
    extraction_output = extraction_service.process_document_extraction(
        db=db_session,
        document_id=doc.id,
        layer2_output=layer3_doc,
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

    # Step 8: Layer 7 Downstream Intelligence Services Query
    intel_service = IntelligenceService(db_session)
    query_req = IntelligenceQueryRequest(
        query_text="What was decided about the budget for Project Titan?",
        project_id="PRJ-TITAN",
    )
    intel_resp = intel_service.execute_query(
        request=query_req,
        caller_role="developer",
    )

    # Assertions on Layer 7 Intelligence Response
    assert intel_resp.query_id is not None
    assert intel_resp.original_query == query_req.query_text
    assert len(intel_resp.answer) > 0
    assert intel_resp.uncertainty_status in [
        UncertaintyStatus.CONFIDENTLY_SUPPORTED,
        UncertaintyStatus.REQUIRES_HUMAN_REVIEW,
    ]
    assert len(intel_resp.evidence_citations) > 0

    # Verify citation provenance traces all the way back to Layer 1 Document
    for cit in intel_resp.evidence_citations:
        assert cit.source_document_id == doc.id
        assert len(cit.quoted_text) > 0
