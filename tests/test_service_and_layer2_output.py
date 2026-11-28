import pytest
from backend.app.ingestion.document_service import document_service
from backend.app.ingestion.schemas import Layer2DocumentOutput, Layer2ChunkOutput
from backend.app.models.document import Document, DocumentChunk


def test_service_ingest_pdf_and_verify_layer2_contract(db_session, sample_pdf_bytes):
    output: Layer2DocumentOutput = document_service.ingest_document(
        db=db_session,
        content=sample_pdf_bytes,
        filename="project_atlas.pdf",
        source_id="DOC-ATLAS-001",
        title="Project Atlas Release Plan",
    )

    # Strict Layer 2 contract validation
    assert isinstance(output, Layer2DocumentOutput)
    assert output.source_id == "DOC-ATLAS-001"
    assert output.source_type == "PDF"
    assert output.title == "Project Atlas Release Plan"
    assert output.version_number == 1
    assert len(output.content_hash) == 64
    assert output.processing_status == "COMPLETED"
    assert len(output.raw_text) > 0
    assert len(output.cleaned_text) > 0
    assert len(output.chunks) >= 2

    # Verify chunk structure
    first_chunk: Layer2ChunkOutput = output.chunks[0]
    assert first_chunk.chunk_id is not None
    assert first_chunk.chunk_index == 0
    assert first_chunk.page_number == 1
    assert len(first_chunk.text) > 0
    assert first_chunk.metadata["source_id"] == "DOC-ATLAS-001"

    second_chunk: Layer2ChunkOutput = output.chunks[1]
    assert second_chunk.chunk_index == 1
    assert second_chunk.page_number == 2

    # Verify Database persistence
    db_doc = db_session.query(Document).filter(Document.id == output.document_id).first()
    assert db_doc is not None
    assert db_doc.source_id == "DOC-ATLAS-001"
    assert db_doc.file_size == len(sample_pdf_bytes)

    db_chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == output.document_id).all()
    assert len(db_chunks) == len(output.chunks)


def test_service_version_lineage_preservation(db_session):
    # Ingest v1
    v1_content = b"# Architecture Decision Record 01\nStatus: Proposed\nWe propose microservices."
    out_v1 = document_service.ingest_document(
        db=db_session,
        content=v1_content,
        filename="adr_01.txt",
        source_id="ADR-001",
    )
    assert out_v1.version_number == 1

    # Ingest v2 of same ADR-001 with updated content
    v2_content = b"# Architecture Decision Record 01\nStatus: Accepted\nWe chose modular monolith."
    out_v2 = document_service.ingest_document(
        db=db_session,
        content=v2_content,
        filename="adr_01_revised.txt",
        source_id="ADR-001",
    )
    assert out_v2.version_number == 2
    assert out_v2.document_id != out_v1.document_id

    # Verify both versions exist in DB
    all_adrs = db_session.query(Document).filter(Document.source_id == "ADR-001").order_by(Document.version_number).all()
    assert len(all_adrs) == 2
    assert all_adrs[0].version_number == 1
    assert all_adrs[1].version_number == 2
    assert all_adrs[1].parent_document_id == all_adrs[0].id


def test_service_exact_duplicate_handling(db_session, sample_csv_bytes):
    # First ingest
    out1 = document_service.ingest_document(
        db=db_session,
        content=sample_csv_bytes,
        filename="data.csv",
        source_id="CSV-DEDUP",
    )
    
    # Second ingest of exact same content
    out2 = document_service.ingest_document(
        db=db_session,
        content=sample_csv_bytes,
        filename="data_copy.csv",
        source_id="CSV-DEDUP",
    )
    
    # Should resolve to the existing record
    assert out1.document_id == out2.document_id
    assert out2.version_number == 1

    count = db_session.query(Document).filter(Document.source_id == "CSV-DEDUP").count()
    assert count == 1


def test_service_soft_deletion(db_session, sample_txt_bytes):
    out = document_service.ingest_document(
        db=db_session,
        content=sample_txt_bytes,
        filename="memo.txt",
        source_id="MEMO-99",
    )

    # Soft delete
    deleted = document_service.soft_delete_document(db=db_session, document_id=out.document_id)
    assert deleted is True

    # Record still exists for historical provenance, but is_archived = True
    db_doc = db_session.query(Document).filter(Document.id == out.document_id).first()
    assert db_doc is not None
    assert db_doc.is_archived is True
    assert db_doc.processing_status == "ARCHIVED"
