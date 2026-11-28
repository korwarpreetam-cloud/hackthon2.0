import pytest
from backend.app.models.document import DocumentChunk
from backend.app.extraction.decision_extractor import decision_extractor
from backend.app.extraction.enums import DecisionStatus, DecisionAction


def test_extract_decisions_from_chunk():
    chunk = DocumentChunk(
        id="chunk-dec-1",
        document_id="doc-dec-1",
        source_id="src-dec-1",
        chunk_index=0,
        text="Alex approved moving the release date from Friday to Tuesday due to additional testing.",
        token_count=13,
    )

    decisions = decision_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-dec-1",
        source_id="src-dec-1",
        document_title="Sprint Minutes",
    )

    assert len(decisions) >= 1
    d = decisions[0]
    assert d.chunk_id == "chunk-dec-1"
    assert d.decision_action in [DecisionAction.MODIFY, DecisionAction.APPROVE]
    assert "Alex" in d.mentioned_decision_makers or "Alex" in d.mentioned_approvers
    assert d.resulting_value == "Tuesday" or d.proposed_value == "Tuesday"
    assert len(d.evidence_references) > 0
    assert d.evidence_references[0].chunk_id == "chunk-dec-1"
    assert d.evidence_references[0].start_position >= 0


def test_extract_rejected_decision():
    chunk = DocumentChunk(
        id="chunk-dec-2",
        document_id="doc-dec-2",
        source_id="src-dec-2",
        chunk_index=0,
        text="The committee rejected the budget expansion request for Q3.",
        token_count=9,
    )

    decisions = decision_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-dec-2",
        source_id="src-dec-2",
        document_title="Budget Committee",
    )

    assert len(decisions) >= 1
    assert decisions[0].stated_status == DecisionStatus.REJECTED_AS_STATED
