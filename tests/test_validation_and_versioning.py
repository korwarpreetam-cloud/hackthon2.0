import pytest
from backend.app.core.exceptions import (
    FileValidationError,
    FileSizeLimitError,
    UnsupportedFormatError,
    CorruptedFileError,
)
from backend.app.ingestion.validator import validate_file, sanitize_filename
from backend.app.ingestion.versioning import versioning_manager
from backend.app.models.document import Document
from backend.app.ingestion.schemas import SourceType


def test_empty_file_rejected():
    with pytest.raises(FileValidationError) as exc:
        validate_file(b"", filename="empty.pdf")
    assert "empty" in str(exc.value)


def test_file_size_limit_rejected():
    large_content = b"x" * 1024 * 1024 * 2  # 2MB
    with pytest.raises(FileSizeLimitError):
        validate_file(large_content, filename="large.txt", max_size=1024 * 1024)  # 1MB limit


def test_unsupported_format_rejected():
    with pytest.raises(UnsupportedFormatError):
        validate_file(b"MZ\x90\x00executable binary", filename="program.exe")


def test_filename_sanitization_path_traversal():
    bad_name = "../../../etc/passwd.txt"
    clean = sanitize_filename(bad_name)
    assert clean == "passwd.txt"
    assert "/" not in clean
    assert ".." not in clean


def test_corrupted_header_detection():
    with pytest.raises(CorruptedFileError):
        validate_file(b"NOT_A_PDF_CONTENT", filename="test.pdf")


def test_version_resolution_initial(db_session):
    res = versioning_manager.resolve_version(
        db=db_session,
        source_id="DOC-ALPHA",
        content_hash="hash_001",
    )
    assert res.is_initial_version is True
    assert res.is_exact_duplicate is False
    assert res.is_new_version is False
    assert res.next_version_number == 1
    assert res.parent_document_id is None


def test_version_resolution_exact_duplicate(db_session):
    # Insert initial document
    doc1 = Document(
        id="doc-v1",
        source_id="DOC-BETA",
        source_type="PDF",
        title="Beta Plan",
        original_filename="beta.pdf",
        file_size=100,
        content_hash="hash_beta_v1",
        version_number=1,
        raw_text="Beta content",
        cleaned_text="Beta content",
        metadata_json={},
    )
    db_session.add(doc1)
    db_session.commit()

    # Re-ingest exact same content
    res = versioning_manager.resolve_version(
        db=db_session,
        source_id="DOC-BETA",
        content_hash="hash_beta_v1",
    )
    assert res.is_exact_duplicate is True
    assert res.is_new_version is False
    assert res.existing_document.id == "doc-v1"
    assert res.next_version_number == 1


def test_version_resolution_new_version(db_session):
    # Insert version 1
    doc1 = Document(
        id="doc-v1",
        source_id="DOC-GAMMA",
        source_type="PDF",
        title="Gamma Specification v1",
        original_filename="gamma_v1.pdf",
        file_size=120,
        content_hash="hash_gamma_v1",
        version_number=1,
        raw_text="Gamma v1 content",
        cleaned_text="Gamma v1 content",
        metadata_json={},
    )
    db_session.add(doc1)
    db_session.commit()

    # Ingest new content with same source_id
    res = versioning_manager.resolve_version(
        db=db_session,
        source_id="DOC-GAMMA",
        content_hash="hash_gamma_v2_new_content",
    )
    assert res.is_exact_duplicate is False
    assert res.is_new_version is True
    assert res.next_version_number == 2
    assert res.parent_document_id == "doc-v1"
