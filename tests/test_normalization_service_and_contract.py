import pytest
from datetime import datetime, timezone
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.extraction.schemas import (
    DocumentExtractionOutput,
    ClaimItem,
    DecisionItem,
    EventItem,
    EntityMentionItem,
    RelationshipCandidateItem,
    EvidenceItem,
    ExtractionQualityMetric,
)
from backend.app.extraction.enums import (
    ExtractionRunStatus,
    EntityType,
    DecisionStatus,
    EventType,
    ExtractedRelationshipType,
)
from backend.app.normalization.normalization_service import NormalizationService
from backend.app.normalization.enums import NormalizationRunStatus
from backend.app.normalization.exceptions import PermissionPropagationError


@pytest.fixture
def sample_extraction_output():
    doc_id = "doc-norm-test-1"
    chunk_id = "chunk-norm-test-1"

    ev1 = EvidenceItem(
        evidence_id="ev-1",
        chunk_id=chunk_id,
        quoted_text="Alex Morgan was appointed Tech Lead",
        start_position=0,
        end_position=11,
    )
    ev2 = EvidenceItem(
        evidence_id="ev-2",
        chunk_id=chunk_id,
        quoted_text="Project Titan is the new platform",
        start_position=15,
        end_position=28,
    )
    ev3 = EvidenceItem(
        evidence_id="ev-3",
        chunk_id=chunk_id,
        quoted_text="Project Titan has an allocated budget of $500,000",
        start_position=30,
        end_position=79,
    )
    ev4 = EvidenceItem(
        evidence_id="ev-4",
        chunk_id=chunk_id,
        quoted_text="Approved $500,000 budget for Project Titan",
        start_position=80,
        end_position=122,
    )

    entities = [
        EntityMentionItem(
            entity_mention_id="ent-1",
            document_id=doc_id,
            chunk_id=chunk_id,
            source_id="test_source",
            original_text="Alex Morgan",
            entity_type=EntityType.EMPLOYEE,
            extraction_confidence=0.98,
            evidence_references=[ev1],
        ),
        EntityMentionItem(
            entity_mention_id="ent-2",
            document_id=doc_id,
            chunk_id=chunk_id,
            source_id="test_source",
            original_text="Project Titan",
            entity_type=EntityType.PROJECT,
            extraction_confidence=0.95,
            evidence_references=[ev2],
        ),
    ]

    claims = [
        ClaimItem(
            claim_id="clm-1",
            document_id=doc_id,
            chunk_id=chunk_id,
            source_id="test_source",
            original_text="Project Titan has an allocated budget of $500,000",
            normalized_statement="Project Titan allocated budget USD 500,000",
            subject_text="Project Titan",
            predicate="allocated_budget",
            object_text="$500,000",
            temporal_expression="2025",
            extraction_confidence=0.92,
            evidence_references=[ev3],
        )
    ]

    decisions = [
        DecisionItem(
            decision_record_id="dec-1",
            document_id=doc_id,
            chunk_id=chunk_id,
            source_id="test_source",
            decision_title="Approve Project Titan Budget",
            decision_description="Approved $500,000 budget for Project Titan",
            decision_subject="Project Titan",
            stated_status=DecisionStatus.APPROVED_AS_STATED,
            mentioned_decision_makers=["Alex Morgan"],
            extraction_confidence=0.96,
            evidence_references=[ev4],
        )
    ]

    events = [
        EventItem(
            event_id="ev-item-1",
            document_id=doc_id,
            chunk_id=chunk_id,
            source_id="test_source",
            event_title="Kickoff Meeting",
            event_description="Project Titan architecture kickoff on Jan 15",
            event_type=EventType.MILESTONE,
            participants=["Project Titan"],
            event_time_expression="2025-01-15",
            extraction_confidence=0.90,
            evidence_references=[],
        )
    ]

    relationships = [
        RelationshipCandidateItem(
            relationship_id="rel-item-1",
            source_record_id="Alex Morgan",
            source_record_type="EMPLOYEE",
            target_record_id="Project Titan",
            target_record_type="PROJECT",
            relationship_type=ExtractedRelationshipType.RELATES_TO,
            extraction_confidence=0.95,
            evidence_references=[],
        )
    ]

    metrics = ExtractionQualityMetric(
        overall_confidence=0.94,
        evidence_grounding_score=1.0,
        claims_count=1,
        decisions_count=1,
        events_count=1,
        entities_count=2,
        rationales_count=0,
        relationships_count=1,
    )

    return DocumentExtractionOutput(
        extraction_run_id="extraction-run-1",
        document_id=doc_id,
        source_id="test_source",
        source_type="TXT",
        title="Project Titan Overview",
        status=ExtractionRunStatus.COMPLETED,
        claims=claims,
        decisions=decisions,
        events=events,
        entity_mentions=entities,
        rationales=[],
        evidence_records=[ev1, ev2, ev3, ev4],
        candidate_relationships=relationships,
        quality_metrics=metrics,
        created_at=datetime.now(timezone.utc),
    )


def test_normalization_service_full_workflow_and_contract(db_session, sample_extraction_output):
    """Test end-to-end normalization service producing valid Layer 4 master contract."""
    # Seed document
    doc = Document(
        id=sample_extraction_output.document_id,
        source_type="TXT",
        source_id="test_source",
        title="Sample Title",
        original_filename="sample.txt",
        file_size=1024,
        content_hash="testhash12345",
        raw_text="Sample raw text",
        cleaned_text="Sample cleaned text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    service = NormalizationService(db_session)
    output = service.process_document(
        document_id=doc.id,
        extraction_output=sample_extraction_output,
    )

    assert output.status == NormalizationRunStatus.COMPLETED
    assert len(output.canonical_entities) == 2
    assert len(output.normalized_claims) == 1
    assert len(output.canonical_decisions) == 1
    assert len(output.canonical_events) == 1
    assert len(output.normalized_relationships) == 1

    # Verify claim normalization
    claim = output.normalized_claims[0]
    assert claim.normalized_unit == "USD"
    assert len(claim.provenance) >= 1

    # Verify decision linkage
    decision = output.canonical_decisions[0]
    assert decision.stated_status == "APPROVED_AS_STATED"
    assert len(decision.provenance) >= 1

    # Verify quality metrics
    assert output.quality_metrics.provenance_completeness == 1.0


def test_normalization_service_blocks_quarantined_document(db_session, sample_extraction_output):
    """Test that unauthorized user is blocked from normalizing a quarantined document."""
    doc = Document(
        id=sample_extraction_output.document_id,
        source_type="TXT",
        source_id="test_source",
        title="Quarantine Title",
        original_filename="sample.txt",
        file_size=1024,
        content_hash="testhash_quarantine",
        raw_text="Sample raw text",
        cleaned_text="Sample cleaned text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.flush()

    policy = DocumentAccessPolicy(
        document_id=doc.id,
        is_quarantined=True,
        classification="RESTRICTED",
    )
    db_session.add(policy)
    db_session.commit()

    service = NormalizationService(db_session)

    with pytest.raises(PermissionPropagationError):
        service.process_document(
            document_id=doc.id,
            extraction_output=sample_extraction_output,
            caller_auth={"roles": ["viewer"], "is_admin": False},
        )
