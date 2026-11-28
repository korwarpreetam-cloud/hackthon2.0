import pytest
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from fastapi import HTTPException

from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.extraction import (
    ExtractionRun,
    ExtractedClaim,
    ExtractedDecision,
    ExtractedEvent,
    ExtractedEntityMention,
    ExtractedRationale,
    EvidenceRecord,
)
from backend.app.context.context_service import context_service
from backend.app.extraction.extraction_service import extraction_service
from backend.app.extraction.enums import ExtractionRunStatus
from backend.app.extraction.schemas import DocumentExtractionOutput


def test_extraction_service_full_workflow_and_contract(db_session: Session):
    # 1. Create a Layer 1 Document with chunks
    doc = Document(
        id="doc-extract-test-1",
        source_id="src-extract-test-1",
        title="Apollo Release Architecture Review",
        original_filename="apollo_review.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=500,
        content_hash="sha256-test-hash-apollo-1",
        raw_text="Alex approved rescheduling the deployment to Tuesday because security identified vulnerabilities during testing. Project Apollo is now scheduled for release next week.",
        cleaned_text="Alex approved rescheduling the deployment to Tuesday because security identified vulnerabilities during testing. Project Apollo is now scheduled for release next week.",
    )
    db_session.add(doc)

    chunk1 = DocumentChunk(
        id="chunk-apollo-1",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=0,
        text="Alex approved rescheduling the deployment to Tuesday because security identified vulnerabilities during testing.",
        token_count=16,
    )
    chunk2 = DocumentChunk(
        id="chunk-apollo-2",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=1,
        text="Project Apollo is now scheduled for release next week.",
        token_count=9,
    )
    db_session.add(chunk1)
    db_session.add(chunk2)
    db_session.commit()

    # 2. Execute Layer 3 Extraction
    auth = {"user_id": "usr-admin", "role": "admin", "department": "Platform"}
    output: DocumentExtractionOutput = extraction_service.process_document_extraction(
        db=db_session,
        document_id=doc.id,
        caller_auth=auth,
    )

    # 3. Verify Master Contract Structure for Layers 4 and 5
    assert output.document_id == doc.id
    assert output.status == ExtractionRunStatus.COMPLETED
    assert output.extraction_run_id is not None
    assert len(output.claims) >= 1
    assert len(output.decisions) >= 1
    assert len(output.evidence_records) >= 1
    assert output.quality_metrics is not None
    assert output.quality_metrics.overall_confidence > 0.0
    assert output.quality_metrics.evidence_grounding_score > 0.0

    # 4. Verify DB Persistence
    db_claims = db_session.query(ExtractedClaim).filter(ExtractedClaim.document_id == doc.id).all()
    assert len(db_claims) == len(output.claims)

    db_decisions = db_session.query(ExtractedDecision).filter(ExtractedDecision.document_id == doc.id).all()
    assert len(db_decisions) == len(output.decisions)

    db_evidence = db_session.query(EvidenceRecord).filter(EvidenceRecord.document_id == doc.id).all()
    assert len(db_evidence) > 0

    run = db_session.query(ExtractionRun).filter(ExtractionRun.id == output.extraction_run_id).first()
    assert run is not None
    assert run.status == "COMPLETED"


def test_extraction_service_idempotent_reprocessing(db_session: Session):
    doc = Document(
        id="doc-extract-idemp-1",
        source_id="src-extract-idemp-1",
        title="Sprint Review",
        original_filename="sprint_review.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=200,
        content_hash="sha256-idemp-hash-1",
        raw_text="The team completed sprint 42 on schedule.",
        cleaned_text="The team completed sprint 42 on schedule.",
    )
    db_session.add(doc)
    chunk = DocumentChunk(
        id="chunk-idemp-1",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=0,
        text="The team completed sprint 42 on schedule.",
        token_count=7,
    )
    db_session.add(chunk)
    db_session.commit()

    # First run
    auth = {"user_id": "usr-dev", "role": "employee", "department": "Engineering"}
    output1 = extraction_service.process_document_extraction(db=db_session, document_id=doc.id, caller_auth=auth)
    initial_claims_count = db_session.query(ExtractedClaim).filter(ExtractedClaim.document_id == doc.id).count()

    # Second run (re-processing)
    output2 = extraction_service.process_document_extraction(db=db_session, document_id=doc.id, caller_auth=auth)
    second_claims_count = db_session.query(ExtractedClaim).filter(ExtractedClaim.document_id == doc.id).count()

    # Should not duplicate claims
    assert initial_claims_count == second_claims_count


def test_extraction_service_blocks_quarantined_document(db_session: Session):
    doc = Document(
        id="doc-extract-quar-1",
        source_id="src-extract-quar-1",
        title="Confidential Legal Review",
        original_filename="legal_review.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=300,
        content_hash="sha256-quar-hash-1",
        raw_text="Highly confidential litigation strategy.",
        cleaned_text="Highly confidential litigation strategy.",
    )
    db_session.add(doc)
    # Add quarantine policy
    policy = DocumentAccessPolicy(
        document_id=doc.id,
        classification="RESTRICTED",
        is_quarantined=True,
    )
    db_session.add(policy)
    db_session.commit()

    auth = {"user_id": "usr-regular", "role": "viewer", "department": "Sales"}
    with pytest.raises(HTTPException) as exc_info:
        extraction_service.process_document_extraction(db=db_session, document_id=doc.id, caller_auth=auth)

    assert exc_info.value.status_code == 403
