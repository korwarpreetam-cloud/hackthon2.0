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
from backend.app.knowledge_store.enums import KnowledgeIngestionStatus, KnowledgeLifecycleStatus


def test_end_to_end_pipeline_layers_1_to_6(db_session: Session):
    """
    Comprehensive pipeline integration testing Layer 1 through Layer 6:
    Layer 1 (Ingestion) -> Layer 2 (Context) -> Layer 3 (Extraction)
    -> Layer 4 (Normalization) -> Layer 5 (Validation) -> Layer 6 (Knowledge Store)
    """
    # Setup canonical employee and project in database for Layer 2 resolution
    emp = Employee(
        id="emp-e2e-1",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex.morgan@company.com",
        department="Engineering",
    )
    prj = Project(
        id="prj-e2e-1",
        project_code="PRJ-TITAN",
        canonical_name="Project Titan",
    )
    db_session.add_all([emp, prj])
    db_session.flush()

    # Step 1: Layer 1 Document
    doc = Document(
        id="doc-e2e-full-1",
        source_id="src-e2e-1",
        title="Project Titan Board Resolution",
        original_filename="titan_board.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=500,
        content_hash="sha256-hash-titan-e2e",
        raw_text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        cleaned_text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    chunk = DocumentChunk(
        id="chunk-e2e-1",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=0,
        text="The board approved the budget allocation of $500,000 for Project Titan. Alex Morgan will lead execution.",
        token_count=18,
    )
    db_session.add(chunk)
    db_session.commit()

    auth = {"sub": "EMP001", "role": "developer"}

    # Step 2: Layer 2 Context Preparation
    layer3_doc = context_service.process_document_context(
        db=db_session,
        document_id=doc.id,
        caller_auth=auth,
    )
    assert layer3_doc.document_id == doc.id

    # Step 3: Layer 3 AI Extraction (Mock LLM)
    extraction_output = extraction_service.process_document_extraction(
        db=db_session,
        document_id=doc.id,
        layer2_output=layer3_doc,
        caller_auth=auth,
    )
    assert extraction_output.document_id == doc.id

    # Step 4: Layer 4 Normalization and Entity Resolution
    norm_service = NormalizationService(db_session)
    layer4_output = norm_service.process_document(
        document_id=doc.id,
        extraction_output=extraction_output,
        caller_auth=auth,
    )
    assert layer4_output.document_id == doc.id

    # Step 5: Layer 5 Claim and Evidence Validation
    val_service = ValidationService(db_session)
    layer5_output = val_service.process_validation(
        document_id=doc.id,
        layer4_output=layer4_output,
    )
    assert layer5_output.document_id == doc.id

    # Step 6: Layer 6 Unified Organizational Knowledge Store
    ks_service = KnowledgeStoreService(db_session)
    layer6_output = ks_service.ingest_validated_knowledge(layer5_output)

    assert layer6_output.status == KnowledgeIngestionStatus.COMPLETED
    assert layer6_output.document_id == doc.id
    assert len(layer6_output.records) > 0
    assert layer6_output.graph_view is not None

    # Verify provenance trace: each record's evidence traces back to doc-e2e-full-1
    for rec in layer6_output.records:
        assert rec.source_document_id == doc.id
        for ev in rec.evidence_links:
            assert ev.source_document_id == doc.id
