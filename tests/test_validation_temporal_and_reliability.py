import pytest
from datetime import datetime, timezone
from backend.app.models.document import Document
from backend.app.validation.temporal.temporal_validity_service import TemporalValidityService
from backend.app.validation.reliability.source_reliability_engine import SourceReliabilityEngine
from backend.app.validation.enums import TemporalValidationOutcome, EvidenceIndependenceStatus


def test_fiscal_calendar_ambiguity_and_impossible_chronology():
    """Test fiscal calendar ambiguity preservation and impossible chronology detection."""
    # When fiscal calendar is unconfigured (None)
    service_unconfigured = TemporalValidityService(fiscal_calendar_start_month=None)
    outcome, expl = service_unconfigured.evaluate_temporal_expression("By Q3 next fiscal year")
    assert outcome == TemporalValidationOutcome.TEMPORALLY_AMBIGUOUS
    assert "no organizational fiscal calendar is configured" in expl

    # Impossible chronology: effective_from > effective_to
    t_from = datetime(2025, 12, 1, tzinfo=timezone.utc)
    t_to = datetime(2025, 1, 1, tzinfo=timezone.utc)
    service = TemporalValidityService(fiscal_calendar_start_month=1)
    outcome_chrono, expl_chrono = service.evaluate_temporal_expression(
        "2025", effective_from=t_from, effective_to=t_to
    )
    assert outcome_chrono == TemporalValidationOutcome.CHRONOLOGY_CONFLICT
    assert "Impossible chronology" in expl_chrono


def test_source_independence_detects_copied_lineage(db_session):
    """Rule: Multiple documents copying the same announcement are NOT independent sources."""
    # Document 1: Parent source
    doc1 = Document(
        id="doc-parent-1",
        source_type="TXT",
        source_id="src1",
        title="Original Release",
        original_filename="orig.txt",
        file_size=500,
        content_hash="shared_hash_123",
        raw_text="Launch announced",
        cleaned_text="Launch announced",
        processing_status="COMPLETED",
    )
    # Document 2: Child document referring to parent
    doc2 = Document(
        id="doc-child-2",
        source_type="TXT",
        source_id="src2",
        title="Copied Release",
        original_filename="copy.txt",
        file_size=500,
        content_hash="shared_hash_123",
        parent_document_id=doc1.id,
        raw_text="Launch announced",
        cleaned_text="Launch announced",
        processing_status="COMPLETED",
    )
    db_session.add(doc1)
    db_session.add(doc2)
    db_session.commit()

    engine = SourceReliabilityEngine(db_session)
    res = engine.evaluate_source_independence(
        document_id=doc2.id,
        referenced_document_ids=[doc1.id],
    )

    assert res.independence_status == EvidenceIndependenceStatus.DERIVED_COPY
    assert res.corroboration_count == 2
    assert res.independent_source_count == 1
    assert "Detected shared document lineage" in res.reliability_explanation
