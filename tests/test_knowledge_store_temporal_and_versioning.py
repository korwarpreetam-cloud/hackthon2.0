import pytest
from datetime import datetime, timezone, timedelta
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.models.document import Document
from backend.app.knowledge_store.knowledge_store_service import KnowledgeStoreService
from backend.app.knowledge_store.temporal.temporal_knowledge_service import TemporalKnowledgeService
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    KnowledgeChangeType,
)


def test_bitemporal_historical_query(db_session):
    """Test bitemporal query distinguishing valid time (effective_from/to) and transaction time (recorded_at)."""
    doc = Document(
        id="doc-temp-1",
        source_type="TXT",
        source_id="src-t1",
        title="Temporal Doc",
        original_filename="t.txt",
        file_size=100,
        content_hash="hash_t1",
        raw_text="Temporal text",
        cleaned_text="Temporal text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    t1 = datetime(2025, 6, 1, tzinfo=timezone.utc)
    t2 = datetime(2025, 12, 31, tzinfo=timezone.utc)

    # Record A: Valid H1 2025 (Jan 1 - June 1), recorded Jan 1
    r_h1 = KnowledgeRecord(
        id="rec-h1",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="titan_lead",
        title="Alex was titan lead in H1",
        description="Alex led Titan",
        lifecycle_status=KnowledgeLifecycleStatus.HISTORICAL.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        effective_from=t0,
        effective_to=t1,
        recorded_at=t0,
    )

    # Record B: Valid H2 2025 (June 1 - Dec 31), recorded June 1
    r_h2 = KnowledgeRecord(
        id="rec-h2",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="titan_lead",
        title="Sam was titan lead in H2",
        description="Sam led Titan",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        effective_from=t1,
        effective_to=t2,
        recorded_at=t1,
    )

    db_session.add_all([r_h1, r_h2])
    db_session.commit()

    temporal_service = TemporalKnowledgeService(db_session)

    # 1. Query valid at March 2025
    march_query = temporal_service.query_as_of(valid_at=datetime(2025, 3, 1, tzinfo=timezone.utc))
    assert len(march_query) == 1
    assert march_query[0].id == "rec-h1"

    # 2. Query valid at September 2025
    sept_query = temporal_service.query_as_of(valid_at=datetime(2025, 9, 1, tzinfo=timezone.utc))
    assert len(sept_query) == 1
    assert sept_query[0].id == "rec-h2"


def test_decision_timeline_reconstruction(db_session):
    """Test historical decision timeline reconstruction."""
    doc = Document(
        id="doc-dec-1",
        source_type="TXT",
        source_id="src-d1",
        title="Decision Doc",
        original_filename="d.txt",
        file_size=100,
        content_hash="hash_d1",
        raw_text="Decision text",
        cleaned_text="Decision text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    service = KnowledgeStoreService(db_session)

    dec_rec = KnowledgeRecord(
        id="dec-titan-1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-titan",
        title="Project Titan Approved",
        description="Budget $500,000 approved",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        version_number=1,
    )
    db_session.add(dec_rec)
    db_session.flush()

    # Create version 1
    service._create_version_snapshot(
        record=dec_rec,
        reason="Initial proposal approved by board",
        change_type=KnowledgeChangeType.CREATED,
    )

    # Update to version 2 (e.g. superseded)
    dec_rec.version_number = 2
    dec_rec.lifecycle_status = KnowledgeLifecycleStatus.SUPERSEDED.value
    service._create_version_snapshot(
        record=dec_rec,
        reason="Superseded by Project Titan Phase 2",
        change_type=KnowledgeChangeType.SUPERSEDED,
    )
    db_session.commit()

    timeline = service.get_decision_timeline("dec-titan")
    assert len(timeline) == 2
    assert "Initial proposal approved" in timeline[0].title
    assert "SUPERSEDED" in timeline[1].status
