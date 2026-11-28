import pytest
from datetime import datetime, timezone
from backend.app.models.document import Document
from backend.app.validation.schemas import (
    Layer5ValidatedKnowledgeOutput,
    EvidenceVerificationRecord,
    ValidatedClaimRecord,
    ValidatedDecisionRecord,
    ValidatedEventRecord,
    ContradictionAssessmentRecord,
    ValidationConfidenceDimension,
    ValidationQualityMetric,
)
from backend.app.validation.enums import (
    EvidenceVerificationOutcome,
    ClaimValidationOutcome,
    ApprovalValidationOutcome,
    ValidationRunStatus,
    ContradictionOutcome,
)
from backend.app.knowledge_store.knowledge_store_service import KnowledgeStoreService
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    KnowledgeIngestionStatus,
)


@pytest.fixture
def sample_layer5_output():
    doc_id = "doc-ks-test-1"
    ev1 = EvidenceVerificationRecord(
        evidence_id="ev_1",
        source_document_id=doc_id,
        quoted_text="The board approved the budget allocation of $500,000",
        verification_status=EvidenceVerificationOutcome.VERIFIED_EXACT,
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Exact quote verified in document text.",
    )

    claims = [
        ValidatedClaimRecord(
            validated_claim_id="vc-1",
            normalized_claim_id="claim-budget-1",
            canonical_claim_text="Project Titan budget is $500,000",
            validation_outcome=ClaimValidationOutcome.SUPPORTED,
            supporting_evidence_ids=["ev_1"],
            confidence_score=1.0,
            explanation="Claim supported by exact board resolution.",
        )
    ]

    decisions = [
        ValidatedDecisionRecord(
            validated_decision_id="vd-1",
            canonical_decision_id="dec-budget-1",
            decision_title="Approved $500,000 budget for Project Titan",
            stated_status="APPROVED_AS_STATED",
            approval_status=ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED,
            authority_status=ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED,
            approver_canonical_id="EMP001",
            decision_history_valid=True,
            cycle_detected=False,
            supporting_evidence_ids=["ev_1"],
            explanation="Approved by authorized CTO within spending limit.",
        )
    ]

    events = [
        ValidatedEventRecord(
            validated_event_id="ve-1",
            canonical_event_id="event-kickoff-1",
            event_title="Titan Kickoff Meeting",
            event_type="MEETING",
            occurred_date_validated=True,
            participant_ids=["EMP001"],
            supporting_evidence_ids=["ev_1"],
            explanation="Meeting verified in project notes.",
        )
    ]

    return Layer5ValidatedKnowledgeOutput(
        validation_run_id="val-run-101",
        document_id=doc_id,
        source_id="src-titan",
        title="Project Titan Overview",
        status=ValidationRunStatus.COMPLETED,
        evidence_verifications=[ev1],
        validated_claims=claims,
        validated_decisions=decisions,
        validated_events=events,
        contradiction_assessments=[],
        reliability_assessments=[],
        human_review_tasks=[],
        confidence_summary=ValidationConfidenceDimension(
            overall_confidence=1.0,
            evidence_integrity=1.0,
            claim_support=1.0,
            source_independence=1.0,
            authority_confidence=1.0,
        ),
        quality_metrics=ValidationQualityMetric(
            total_claims_evaluated=1,
            supported_claims_count=1,
            decisions_evaluated=1,
            authority_verified_count=1,
        ),
        created_at=datetime.now(timezone.utc),
    )


def test_knowledge_store_ingestion_and_layer7_contract(db_session, sample_layer5_output):
    """Test full Layer 6 ingestion producing standardized Layer6KnowledgeStoreOutput contract."""
    # Ensure document exists in database
    doc = Document(
        id=sample_layer5_output.document_id,
        source_type="TXT",
        source_id="src-titan",
        title="Project Titan Overview",
        original_filename="titan.txt",
        file_size=500,
        content_hash="hash_titan_ks",
        raw_text="The board approved the budget allocation of $500,000",
        cleaned_text="The board approved the budget allocation of $500,000",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    service = KnowledgeStoreService(db_session)
    output = service.ingest_validated_knowledge(sample_layer5_output)

    assert output.status == KnowledgeIngestionStatus.COMPLETED
    assert len(output.records) == 3  # 1 claim, 1 decision, 1 event
    assert len(output.relationships) >= 2  # cross-record edges
    assert output.graph_view is not None
    assert len(output.graph_view.nodes) == 3

    # Check typed claim record
    claim_rec = next(r for r in output.records if r.record_type == KnowledgeRecordType.CLAIM)
    assert claim_rec.canonical_identifier == "claim-budget-1"
    assert claim_rec.validation_status == KnowledgeValidationStatus.SUPPORTED
    assert claim_rec.lifecycle_status == KnowledgeLifecycleStatus.ACTIVE
    assert claim_rec.claim_data is not None
    assert len(claim_rec.evidence_links) == 1
    assert claim_rec.evidence_links[0].evidence_id == "ev_1"

    # Check typed decision record
    dec_rec = next(r for r in output.records if r.record_type == KnowledgeRecordType.DECISION)
    assert dec_rec.canonical_identifier == "dec-budget-1"
    assert dec_rec.decision_data.approver_canonical_id == "EMP001"
    assert dec_rec.decision_data.approval_status == "APPROVER_AUTHORITY_VERIFIED"


def test_knowledge_store_idempotent_reingestion_creates_versions(db_session, sample_layer5_output):
    """Test that re-ingestion does not duplicate primary records, but records version snapshots."""
    doc = Document(
        id=sample_layer5_output.document_id,
        source_type="TXT",
        source_id="src-titan",
        title="Project Titan Overview",
        original_filename="titan.txt",
        file_size=500,
        content_hash="hash_titan_ks2",
        raw_text="The board approved the budget allocation of $500,000",
        cleaned_text="The board approved the budget allocation of $500,000",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    service = KnowledgeStoreService(db_session)
    # First ingestion
    service.ingest_validated_knowledge(sample_layer5_output)

    # Re-ingest
    output2 = service.ingest_validated_knowledge(sample_layer5_output)

    assert output2.status == KnowledgeIngestionStatus.COMPLETED
    claim_rec = next(r for r in output2.records if r.record_type == KnowledgeRecordType.CLAIM)
    assert claim_rec.version_number == 2

    # Check version history
    versions = service.temporal_service.get_record_version_history(claim_rec.id)
    assert len(versions) == 2
    assert versions[0].version_number == 1
    assert versions[1].version_number == 2
