import pytest
from datetime import datetime, timezone
from backend.app.models.normalization import CanonicalDecision, CanonicalEvent, NormalizedRelationship
from backend.app.normalization.decision_resolution.decision_identity_resolver import DecisionIdentityResolver
from backend.app.normalization.event_normalization.event_normalizer import EventNormalizer
from backend.app.normalization.relationship_resolution.relationship_consolidator import RelationshipConsolidator


def test_decision_resolution_and_reversal(db_session):
    """Test decision deduplication and tracking reversals via previous_decision_id."""
    resolver = DecisionIdentityResolver(db_session)

    # Initial approved decision
    d1, is_new1, prev1 = resolver.resolve_decision(
        decision_text="Adopt Vendor Alpha for cloud hosting services",
        title="Adopt Vendor Alpha",
        stated_status="APPROVED_AS_STATED",
        document_id="doc-1",
    )
    assert is_new1 is True
    assert prev1 is None
    assert d1.stated_status == "APPROVED_AS_STATED"

    # Subsequent reversal decision
    d2, is_new2, prev2 = resolver.resolve_decision(
        decision_text="Reversed previous decision to adopt Vendor Alpha due to compliance issues",
        title="Adopt Vendor Alpha",
        stated_status="REVERSED",
        document_id="doc-2",
    )
    assert is_new2 is True
    assert prev2 is not None
    assert prev2.id == d1.id
    assert d2.previous_decision_id == d1.id
    assert d2.stated_status == "REVERSED"


def test_event_normalization_and_deduplication(db_session):
    """Test event normalization and cross-document deduplication."""
    normalizer = EventNormalizer(db_session)

    dt = datetime(2025, 4, 1, 10, 0, tzinfo=timezone.utc)
    ev1, is_new1 = normalizer.normalize_event(
        event_description="Project Beta kickoff meeting held",
        title="Project Beta Kickoff",
        event_type="MEETING",
        occurred_date=dt,
        temporal_anchor="2025-04-01",
        document_id="doc-1",
    )
    assert is_new1 is True
    assert ev1.title == "Project Beta Kickoff"

    # Ingest from another meeting summary
    ev2, is_new2 = normalizer.normalize_event(
        event_description="Project Beta kickoff meeting",
        title="Project Beta Kickoff",
        event_type="MEETING",
        occurred_date=dt,
        temporal_anchor="2025-04-01",
        document_id="doc-2",
    )
    assert is_new2 is False
    assert ev2.id == ev1.id


def test_relationship_consolidation(db_session):
    """Test consolidating directed edges between canonical entities."""
    consolidator = RelationshipConsolidator(db_session)

    r1, is_new1 = consolidator.consolidate_relationship(
        source_canonical_id="entity-alice",
        relationship_type="OWNS_PROJECT",
        target_canonical_id="entity-project-x",
        document_id="doc-1",
    )
    assert is_new1 is True
    assert r1.relationship_type == "OWNS_PROJECT"

    # Duplicate edge in another document
    r2, is_new2 = consolidator.consolidate_relationship(
        source_canonical_id="entity-alice",
        relationship_type="OWNS_PROJECT",
        target_canonical_id="entity-project-x",
        document_id="doc-2",
    )
    assert is_new2 is False
    assert r2.id == r1.id
