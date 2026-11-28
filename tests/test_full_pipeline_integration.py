import pytest
from backend.app.ingestion.document_service import document_service
from backend.app.ingestion.schemas import (
    Layer2DocumentOutput,
    SourceType,
    ProcessingStatus,
)
from backend.app.models.document import Document, DocumentChunk


def test_full_pipeline_all_formats_integration(
    db_session,
    sample_pdf_bytes,
    sample_docx_bytes,
    sample_csv_bytes,
    sample_txt_bytes,
):
    """
    Comprehensive integration test testing all file formats end-to-end
    through the DocumentService into the database, verifying Layer 2 output compliance.
    """
    test_cases = [
        ("DOC-PDF-100", "atlas.pdf", sample_pdf_bytes, "PDF", "Atlas Release Plan"),
        ("DOC-DOCX-200", "sop.docx", sample_docx_bytes, "DOCX", "SOP Deployment Guide"),
        ("DOC-CSV-300", "tickets.csv", sample_csv_bytes, "CSV", "Project Tickets"),
        ("DOC-TXT-400", "incident.txt", sample_txt_bytes, "TXT", "Postmortem Report"),
    ]

    outputs = []
    for source_id, filename, content, expected_type, title in test_cases:
        output = document_service.ingest_document(
            db=db_session,
            content=content,
            filename=filename,
            source_id=source_id,
            title=title,
        )
        assert isinstance(output, Layer2DocumentOutput)
        assert output.source_id == source_id
        assert output.source_type == expected_type
        assert output.processing_status == ProcessingStatus.COMPLETED.value
        assert len(output.chunks) > 0
        assert len(output.raw_text) > 0
        assert len(output.cleaned_text) > 0
        outputs.append(output)

    # Verify all records exist in DB
    all_docs = db_session.query(Document).all()
    assert len(all_docs) == 4

    all_chunks = db_session.query(DocumentChunk).all()
    total_chunk_count = sum(len(o.chunks) for o in outputs)
    assert len(all_chunks) == total_chunk_count


def test_provenance_and_versioning_audit(db_session, sample_pdf_bytes):
    """
    Verify complete audit trail:
    - v1 created
    - v2 created
    - Exact duplicate of v2 attempted -> returns v2 without creating v3
    - Lineage links v2.parent_document_id -> v1.id
    """
    # 1. Ingest v1
    v1 = document_service.ingest_document(
        db=db_session,
        content=sample_pdf_bytes,
        filename="plan_v1.pdf",
        source_id="PROV-001",
        title="Plan v1",
    )
    assert v1.version_number == 1

    # 2. Ingest v2 (different bytes)
    modified_pdf = sample_pdf_bytes + b"\n% EOF comment addition"
    v2 = document_service.ingest_document(
        db=db_session,
        content=modified_pdf,
        filename="plan_v2.pdf",
        source_id="PROV-001",
        title="Plan v2",
    )
    assert v2.version_number == 2

    # 3. Duplicate upload of v2
    dup = document_service.ingest_document(
        db=db_session,
        content=modified_pdf,
        filename="plan_v2_reupload.pdf",
        source_id="PROV-001",
    )
    assert dup.document_id == v2.document_id
    assert dup.version_number == 2

    # Verify total documents for PROV-001 is exactly 2
    docs = db_session.query(Document).filter(Document.source_id == "PROV-001").order_by(Document.version_number).all()
    assert len(docs) == 2
    assert docs[0].version_number == 1
    assert docs[1].version_number == 2
    assert docs[1].parent_document_id == docs[0].id
