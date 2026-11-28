import pytest
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeEvidenceLink
from backend.app.knowledge_store.knowledge_store_service import KnowledgeStoreService
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.knowledge_store.exceptions import KnowledgeSecurityError


def test_knowledge_access_denies_quarantined_document(db_session):
    """Test that callers are rejected with KnowledgeSecurityError on quarantined document records."""
    doc = Document(
        id="doc-quar-1",
        source_type="TXT",
        source_id="src-q1",
        title="Quarantine Doc",
        original_filename="q.txt",
        file_size=100,
        content_hash="hash_q1",
        raw_text="Malware text",
        cleaned_text="Malware text",
        processing_status="COMPLETED",
    )
    policy = DocumentAccessPolicy(
        document_id=doc.id,
        classification="CONFIDENTIAL",
        is_quarantined=True,
    )
    rec = KnowledgeRecord(
        id="rec-q1",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="q-claim",
        title="Quarantine claim",
        description="Dangerous statement",
        source_document_id=doc.id,
        classification="CONFIDENTIAL",
        is_quarantined=True,
    )
    db_session.add_all([doc, policy, rec])
    db_session.commit()

    service = KnowledgeStoreService(db_session)

    # Standard caller rejected
    with pytest.raises(KnowledgeSecurityError):
        service.get_record(rec.id, caller_role="INTERNAL_USER")

    # Security officer / admin allowed
    admin_rec = service.get_record(rec.id, caller_role="SECURITY_OFFICER")
    assert admin_rec.id == rec.id


def test_knowledge_reconciliation_detects_duplicates_and_broken_provenance(db_session):
    """Test that reconciliation service detects duplicates, orphans, and broken provenance."""
    doc = Document(
        id="doc-recon-1",
        source_type="TXT",
        source_id="src-r1",
        title="Recon Doc",
        original_filename="r.txt",
        file_size=100,
        content_hash="hash_r1",
        raw_text="Recon text",
        cleaned_text="Recon text",
        processing_status="COMPLETED",
    )
    # Duplicate active records with same canonical_identifier
    r1 = KnowledgeRecord(
        id="rec-dup-1",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="claim-dup",
        title="Duplicate claim 1",
        description="d1",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        source_document_id=doc.id,
    )
    r2 = KnowledgeRecord(
        id="rec-dup-2",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="claim-dup",
        title="Duplicate claim 2",
        description="d2",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        source_document_id=doc.id,
    )
    # Orphan record pointing to non-existent document
    r_orphan = KnowledgeRecord(
        id="rec-orphan",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="claim-orphan",
        title="Orphan claim",
        description="Missing doc",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        source_document_id="missing-doc-id-999",
    )
    # Broken evidence link pointing to missing chunk
    ev_broken = KnowledgeEvidenceLink(
        id="ev-broken-1",
        knowledge_record_id=r1.id,
        evidence_id="ev_b1",
        source_document_id=doc.id,
        source_chunk_id="missing-chunk-id-999",
        quoted_text="broken quote",
    )
    db_session.add_all([doc, r1, r2, r_orphan, ev_broken])
    db_session.commit()

    service = KnowledgeStoreService(db_session)
    report = service.reconciliation_service.run_reconciliation()

    assert report.is_consistent is False
    assert report.duplicates_detected >= 1
    assert report.orphans_detected >= 1
    assert report.broken_provenance_detected >= 1
