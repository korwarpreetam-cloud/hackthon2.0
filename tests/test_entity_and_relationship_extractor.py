import pytest
from backend.app.models.document import DocumentChunk
from backend.app.extraction.entity_extractor import entity_extractor
from backend.app.extraction.relationship_extractor import relationship_extractor
from backend.app.extraction.schemas import ClaimItem, DecisionItem, EventItem, RationaleItem
from backend.app.extraction.enums import EntityType, ExtractedRelationshipType
from backend.app.context.schemas import (
    Layer3DocumentOutput,
    EmployeeMentionOutput,
    ProjectMentionOutput,
    ResolutionStatus,
    ResolutionMethod,
    TemporalContextOutput,
    VersionContextOutput,
    AccessContextOutput,
    ClassificationLabel,
    ResolutionSummary,
    ContextProcessingStatus,
)
from datetime import datetime, timezone


def test_extract_entities_with_layer2_context():
    chunk = DocumentChunk(
        id="chunk-ent-1",
        document_id="doc-ent-1",
        source_id="src-ent-1",
        chunk_index=0,
        text="Alex and Sarah reviewed Project Apollo deliverables yesterday.",
        token_count=8,
    )

    # Provide Layer 2 context
    l2_context = Layer3DocumentOutput(
        document_id="doc-ent-1",
        source_id="src-ent-1",
        source_type="TXT",
        title="Apollo Sync",
        temporal_context=TemporalContextOutput(document_id="doc-ent-1"),
        version_context=VersionContextOutput(document_id="doc-ent-1", source_id="src-ent-1", version_number=1, content_hash="abc", version_created_at=datetime.now(timezone.utc)),
        access_context=AccessContextOutput(document_id="doc-ent-1", classification=ClassificationLabel.INTERNAL, policy_source="DEFAULT"),
        resolution_summary=ResolutionSummary(),
        processing_status=ContextProcessingStatus.COMPLETED,
        employee_mentions=[
            EmployeeMentionOutput(
                mention_id="m-1",
                original_text="Alex",
                employee_id="EMP-ALEX-01",
                canonical_name="Alex Mercer",
                department="Platform",
                resolution_status=ResolutionStatus.RESOLVED,
                resolution_method=ResolutionMethod.CANONICAL_NAME,
                confidence=0.98,
            )
        ],
        project_associations=[
            ProjectMentionOutput(
                project_mention_id="m-2",
                original_text="Project Apollo",
                project_code="PRJ-APOLLO",
                canonical_name="Apollo Cloud Migration",
                resolution_status=ResolutionStatus.RESOLVED,
                resolution_method=ResolutionMethod.EXACT_ID,
                confidence=0.99,
            )
        ],
    )

    entities = entity_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-ent-1",
        source_id="src-ent-1",
        layer2_context=l2_context,
        document_title="Apollo Sync",
    )

    assert len(entities) >= 2
    alex_ent = next((e for e in entities if e.original_text == "Alex"), None)
    assert alex_ent is not None
    assert alex_ent.canonical_entity_id == "EMP-ALEX-01"
    assert alex_ent.entity_type == EntityType.EMPLOYEE

    apollo_ent = next((e for e in entities if e.original_text == "Project Apollo"), None)
    assert apollo_ent is not None
    assert apollo_ent.canonical_entity_id == "PRJ-APOLLO"
    assert apollo_ent.entity_type == EntityType.PROJECT


def test_extract_relationships_from_chunk():
    chunk = DocumentChunk(
        id="chunk-rel-1",
        document_id="doc-rel-1",
        source_id="src-rel-1",
        chunk_index=0,
        text="The release was rescheduled because security testing identified critical vulnerabilities.",
        token_count=10,
    )

    decisions = [
        DecisionItem(
            decision_record_id="dec-1",
            document_id="doc-rel-1",
            chunk_id=chunk.id,
            decision_title="Reschedule release",
            decision_description="The release was rescheduled",
            decision_subject="Release",
        )
    ]
    rationales = [
        RationaleItem(
            rationale_id="rat-1",
            document_id="doc-rel-1",
            chunk_id=chunk.id,
            rationale_text="security testing identified critical vulnerabilities",
            supporting_statement="vulnerabilities",
        )
    ]

    relationships = relationship_extractor.extract_from_chunk(
        chunk=chunk,
        claims=[],
        decisions=decisions,
        events=[],
        rationales=rationales,
    )

    assert len(relationships) >= 1
    rel = relationships[0]
    assert rel.relationship_type == ExtractedRelationshipType.RATIONALE_SUPPORTS_DECISION
