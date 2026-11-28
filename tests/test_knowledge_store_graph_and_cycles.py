import pytest
from datetime import datetime, timezone
from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeRelationship
from backend.app.models.document import Document
from backend.app.knowledge_store.relationship_store.knowledge_graph_service import KnowledgeGraphService
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    GraphRelationshipType,
)
from backend.app.knowledge_store.exceptions import KnowledgeCycleError


def test_knowledge_graph_traversal_and_neighbors(db_session):
    """Test indexed graph traversal up to max depth and immediate neighbor lookups."""
    doc = Document(
        id="doc-graph-1",
        source_type="TXT",
        source_id="src-g1",
        title="Graph Doc",
        original_filename="g.txt",
        file_size=100,
        content_hash="hash_g1",
        raw_text="Graph content",
        cleaned_text="Graph content",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    n1 = KnowledgeRecord(
        id="node-1",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="c1",
        title="Claim 1",
        description="Claim desc",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        classification="INTERNAL",
    )
    n2 = KnowledgeRecord(
        id="node-2",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="d1",
        title="Decision 1",
        description="Decision desc",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        classification="INTERNAL",
    )
    n3 = KnowledgeRecord(
        id="node-3",
        record_type=KnowledgeRecordType.EVENT.value,
        canonical_identifier="e1",
        title="Event 1",
        description="Event desc",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
        classification="INTERNAL",
    )
    db_session.add_all([n1, n2, n3])
    db_session.flush()

    edge1 = KnowledgeRelationship(
        id="edge-1",
        source_record_id=n1.id,
        source_node_type=n1.record_type,
        target_record_id=n2.id,
        target_node_type=n2.record_type,
        relationship_type=GraphRelationshipType.CLAIM_REFERENCES_DECISION.value,
        confidence=1.0,
    )
    edge2 = KnowledgeRelationship(
        id="edge-2",
        source_record_id=n2.id,
        source_node_type=n2.record_type,
        target_record_id=n3.id,
        target_node_type=n3.record_type,
        relationship_type=GraphRelationshipType.DECISION_REFERENCED_IN_EVENT.value,
        confidence=1.0,
    )
    db_session.add_all([edge1, edge2])
    db_session.commit()

    service = KnowledgeGraphService(db_session)

    # 1. Immediate neighbors
    neighbors = service.get_neighbors(n1.id, direction="OUT")
    assert len(neighbors) == 1
    assert neighbors[0].target_record_id == n2.id

    # 2. Subgraph traversal from n1 with depth=2
    subgraph = service.traverse_subgraph(start_node_id=n1.id, max_depth=2)
    assert len(subgraph.nodes) == 3
    assert len(subgraph.edges) == 2


def test_knowledge_graph_supersession_cycle_detection(db_session):
    """Test that attempting to create a directed cycle in supersession chains raises KnowledgeCycleError."""
    doc = Document(
        id="doc-cycle-1",
        source_type="TXT",
        source_id="src-c1",
        title="Cycle Doc",
        original_filename="c.txt",
        file_size=100,
        content_hash="hash_c1",
        raw_text="Cycle text",
        cleaned_text="Cycle text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    # Create 3 decisions: d1, d2, d3
    d1 = KnowledgeRecord(
        id="dec-node-1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="d1",
        title="Decision 1",
        description="d1",
        source_document_id=doc.id,
    )
    d2 = KnowledgeRecord(
        id="dec-node-2",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="d2",
        title="Decision 2",
        description="d2",
        source_document_id=doc.id,
    )
    d3 = KnowledgeRecord(
        id="dec-node-3",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="d3",
        title="Decision 3",
        description="d3",
        source_document_id=doc.id,
    )
    db_session.add_all([d1, d2, d3])
    db_session.flush()

    # d1 supersedes d2
    e1 = KnowledgeRelationship(
        id="e-sup-1",
        source_record_id=d1.id,
        source_node_type=d1.record_type,
        target_record_id=d2.id,
        target_node_type=d2.record_type,
        relationship_type=GraphRelationshipType.DECISION_SUPERSEDES_DECISION.value,
    )
    # d2 supersedes d3
    e2 = KnowledgeRelationship(
        id="e-sup-2",
        source_record_id=d2.id,
        source_node_type=d2.record_type,
        target_record_id=d3.id,
        target_node_type=d3.record_type,
        relationship_type=GraphRelationshipType.DECISION_SUPERSEDES_DECISION.value,
    )
    db_session.add_all([e1, e2])
    db_session.commit()

    service = KnowledgeGraphService(db_session)

    # Now attempt: d3 supersedes d1 (creates cycle: d1 -> d2 -> d3 -> d1)
    with pytest.raises(KnowledgeCycleError) as exc_info:
        service.check_acyclic_relationship(
            source_id=d3.id,
            target_id=d1.id,
            relationship_type=GraphRelationshipType.DECISION_SUPERSEDES_DECISION.value,
        )
    assert "prohibited directed cycle" in str(exc_info.value)
