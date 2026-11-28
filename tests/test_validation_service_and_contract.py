import pytest
from datetime import datetime, timezone
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.normalization.schemas import (
    Layer4NormalizedKnowledgeOutput,
    CanonicalEntityRecord,
    NormalizedClaimRecord,
    CanonicalDecisionRecord,
    CanonicalEventRecord,
    NormalizedRelationshipRecord,
    ConflictCandidateRecord,
    ProvenanceLink,
    NormalizationQualityMetric,
)
from backend.app.normalization.enums import NormalizationRunStatus
from backend.app.validation.validation_service import ValidationService
from backend.app.validation.enums import ValidationRunStatus, ClaimValidationOutcome
from backend.app.validation.exceptions import PermissionDeniedError


@pytest.fixture
def sample_layer4_output():
    doc_id = "doc-val-test-1"

    prov1 = ProvenanceLink(
        document_id=doc_id,
        source_record_id="claim-1",
        source_record_type="CLAIM",
        quoted_text="The board approved the budget allocation of $500,000",
        start_position=0,
        end_position=52,
    )
    prov2 = ProvenanceLink(
        document_id=doc_id,
        source_record_id="decision-1",
        source_record_type="DECISION",
        quoted_text="Approved $500,000 budget for Project Titan",
        start_position=54,
        end_position=96,
    )

    claims = [
        NormalizedClaimRecord(
            normalized_claim_id="claim-1",
            canonical_claim_text="Project Titan budget is $500,000",
            normalized_predicate="budget",
            normalized_object="USD 500,000.00",
            normalized_value="500000",
            normalized_unit="USD",
            claim_fingerprint="fp1",
            provenance=[prov1],
        )
    ]

    decisions = [
        CanonicalDecisionRecord(
            canonical_decision_id="decision-1",
            normalized_action="APPROVE",
            normalized_decision_description="Approved $500,000 budget for Project Titan",
            stated_status="APPROVED_AS_STATED",
            provenance=[prov2],
        )
    ]

    events = [
        CanonicalEventRecord(
            canonical_event_id="event-1",
            normalized_title="Kickoff",
            event_type="MILESTONE",
            normalized_description="Kickoff meeting",
            event_start="2025",
        )
    ]

    metrics = NormalizationQualityMetric(
        overall_quality=1.0,
        entity_resolution_rate=1.0,
        claim_grouping_ratio=1.0,
        decision_linkage_count=1,
        conflicts_detected_count=0,
        provenance_completeness=1.0,
    )

    return Layer4NormalizedKnowledgeOutput(
        normalization_run_id="norm-run-1",
        document_id=doc_id,
        source_id="test_src",
        title="Project Titan Overview",
        status=NormalizationRunStatus.COMPLETED,
        canonical_entities=[],
        entity_resolutions=[],
        normalized_claims=claims,
        canonical_decisions=decisions,
        canonical_events=events,
        normalized_relationships=[],
        conflict_candidates=[],
        provenance_records=[prov1, prov2],
        quality_metrics=metrics,
        created_at=datetime.now(timezone.utc),
    )


def test_validation_service_full_workflow_and_contract(db_session, sample_layer4_output):
    """Test full Layer 5 validation producing standardized Layer5ValidatedKnowledgeOutput contract."""
    doc = Document(
        id=sample_layer4_output.document_id,
        source_type="TXT",
        source_id="test_src",
        title="Project Titan Overview",
        original_filename="titan.txt",
        file_size=500,
        content_hash="hash_titan",
        raw_text="The board approved the budget allocation of $500,000. Approved $500,000 budget for Project Titan.",
        cleaned_text="The board approved the budget allocation of $500,000. Approved $500,000 budget for Project Titan.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    service = ValidationService(db_session)
    output = service.process_validation(
        document_id=doc.id,
        layer4_output=sample_layer4_output,
    )

    assert output.status == ValidationRunStatus.COMPLETED
    assert len(output.evidence_verifications) >= 2
    assert len(output.validated_claims) == 1
    assert len(output.validated_decisions) == 1
    assert len(output.validated_events) == 1

    claim = output.validated_claims[0]
    assert claim.validation_outcome == ClaimValidationOutcome.SUPPORTED
    assert len(claim.supporting_evidence_ids) >= 1

    decision = output.validated_decisions[0]
    assert decision.decision_history_valid is True
    assert decision.cycle_detected is False

    # Check 5-dimensional confidence summary
    assert output.confidence_summary.overall_confidence > 0.0
    assert output.confidence_summary.evidence_integrity == 1.0


def test_validation_service_denies_quarantined_document(db_session, sample_layer4_output):
    """Test that unauthorized callers are rejected with PermissionDeniedError on quarantined documents."""
    doc = Document(
        id=sample_layer4_output.document_id,
        source_type="TXT",
        source_id="test_src",
        title="Secret Titan",
        original_filename="secret.txt",
        file_size=500,
        content_hash="hash_secret",
        raw_text="The board approved budget.",
        cleaned_text="The board approved budget.",
        processing_status="COMPLETED",
    )
    policy = DocumentAccessPolicy(
        document_id=doc.id,
        is_quarantined=True,
        classification="RESTRICTED",
    )
    db_session.add(doc)
    db_session.add(policy)
    db_session.commit()

    service = ValidationService(db_session)

    with pytest.raises(PermissionDeniedError):
        service.process_validation(
            document_id=doc.id,
            layer4_output=sample_layer4_output,
            caller_auth={"roles": ["viewer"], "is_admin": False},
        )
