import pytest
from backend.app.models.document import DocumentChunk
from backend.app.extraction.event_extractor import event_extractor
from backend.app.extraction.rationale_extractor import rationale_extractor
from backend.app.extraction.enums import EventType, RationaleType


def test_extract_events_from_chunk():
    chunk = DocumentChunk(
        id="chunk-ev-1",
        document_id="doc-ev-1",
        source_id="src-ev-1",
        chunk_index=0,
        text="Alex attended the Architecture Review meeting for PRJ-ATLAS release planning.",
        token_count=10,
    )

    events = event_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-ev-1",
        source_id="src-ev-1",
        document_title="Review Notes",
    )

    assert len(events) >= 1
    ev = events[0]
    assert ev.chunk_id == "chunk-ev-1"
    assert ev.event_type in [EventType.MEETING, EventType.RELEASE]
    assert "Alex" in ev.participants
    assert "PRJ-ATLAS" in ev.project_references
    assert len(ev.evidence_references) > 0


def test_extract_rationales_from_chunk():
    chunk = DocumentChunk(
        id="chunk-rat-1",
        document_id="doc-rat-1",
        source_id="src-rat-1",
        chunk_index=0,
        text="We postponed the rollout because critical security vulnerabilities were identified during testing.",
        token_count=13,
    )

    rationales = rationale_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-rat-1",
        related_decision_id="dec-123",
        document_title="Rollout Advisory",
    )

    assert len(rationales) >= 1
    rat = rationales[0]
    assert rat.chunk_id == "chunk-rat-1"
    assert rat.related_decision_id == "dec-123"
    assert rat.rationale_type == RationaleType.SECURITY_CONSIDERATION
    assert len(rat.evidence_references) > 0
