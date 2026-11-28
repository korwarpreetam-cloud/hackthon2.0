import pytest
from datetime import datetime, timezone
from backend.app.models.document import Document
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeEvidenceLink,
    KnowledgeRecordVersion,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    KnowledgeChangeType,
)
from backend.app.intelligence.intelligence_service import IntelligenceService
from backend.app.intelligence.schemas import IntelligenceQueryRequest


def test_decision_intelligence_authority_separation(db_session):
    """Test decision intelligence separates stated approval from verified policy authority."""
    doc = Document(
        id="doc-dec-intel-1",
        source_type="TXT",
        source_id="src-d1",
        title="Database Resolution",
        original_filename="db.txt",
        file_size=100,
        content_hash="h_db1",
        raw_text="The committee approved PostgreSQL migration.",
        cleaned_text="The committee approved PostgreSQL migration.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    rec = KnowledgeRecord(
        id="rec-dec-pg-1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-pg-migration",
        title="Migrate to PostgreSQL",
        description="Chose PostgreSQL for ACID compliance and JSON support.",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        version_number=1,
    )
    db_session.add(rec)
    db_session.flush()

    dec = KnowledgeDecision(
        knowledge_record_id=rec.id,
        canonical_decision_id="dec-pg-migration",
        decision_action="APPROVE",
        stated_status="APPROVED_AS_STATED",
        approval_status="APPROVER_AUTHORITY_VERIFIED",
        authority_status="APPROVER_AUTHORITY_VERIFIED",
        approver_canonical_id="EMP001",
        cycle_detected=False,
    )
    db_session.add(dec)

    ev = KnowledgeEvidenceLink(
        id="ev-dec-1",
        knowledge_record_id=rec.id,
        evidence_id="ev_pg_1",
        source_document_id=doc.id,
        quoted_text="The committee approved PostgreSQL migration.",
        exact_match=True,
        verification_status="VERIFIED_EXACT",
    )
    db_session.add(ev)

    # Add version snapshot
    ver = KnowledgeRecordVersion(
        knowledge_record_id=rec.id,
        version_number=1,
        change_type=KnowledgeChangeType.CREATED.value,
        change_reason="Initial board resolution",
        state_snapshot_json={"lifecycle_status": "ACTIVE"},
    )
    db_session.add(ver)
    db_session.commit()

    service = IntelligenceService(db_session)
    service.retrieval_service.search_service.index_record(rec)
    db_session.commit()

    resp = service.decision_service.analyze_decision("dec-pg-migration")

    assert resp.canonical_decision_id == "dec-pg-migration"
    assert resp.stated_status == "APPROVED_AS_STATED"
    assert resp.approval_status == "APPROVER_AUTHORITY_VERIFIED"
    assert resp.authority_status == "APPROVER_AUTHORITY_VERIFIED"
    assert resp.approver_canonical_id == "EMP001"
    assert resp.is_authority_verified is True
    assert len(resp.timeline) == 1
    assert len(resp.evidence_citations) == 1
    assert resp.evidence_citations[0].quoted_text == "The committee approved PostgreSQL migration."


def test_decision_intelligence_unauthorized_approver_flagged(db_session):
    """Test that decision intelligence explicitly surfaces unverified approver authority."""
    doc = Document(
        id="doc-dec-unauth-1",
        source_type="TXT",
        source_id="src-d2",
        title="Unauth Decision",
        original_filename="d2.txt",
        file_size=100,
        content_hash="h_d2",
        raw_text="Intern approved $5M acquisition.",
        cleaned_text="Intern approved $5M acquisition.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    rec = KnowledgeRecord(
        id="rec-dec-unauth",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-unauth-budget",
        title="Acquire Vendor XYZ for $5M",
        description="Attempted acquisition approval.",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.REQUIRES_HUMAN_REVIEW.value,
        source_document_id=doc.id,
    )
    db_session.add(rec)
    db_session.flush()

    dec = KnowledgeDecision(
        knowledge_record_id=rec.id,
        canonical_decision_id="dec-unauth-budget",
        decision_action="APPROVE",
        stated_status="APPROVED_AS_STATED",
        approval_status="APPROVAL_OCCURRED",
        authority_status="APPROVER_UNAUTHORIZED",
        approver_canonical_id="EMP999",
        cycle_detected=False,
    )
    db_session.add(dec)
    db_session.commit()

    service = IntelligenceService(db_session)
    resp = service.decision_service.analyze_decision("dec-unauth-budget")

    assert resp.is_authority_verified is False
    assert resp.authority_status == "APPROVER_UNAUTHORIZED"
    assert any("exceeded financial limit" in u or "lacked designated policy authority" in u for u in resp.unresolved_questions)
