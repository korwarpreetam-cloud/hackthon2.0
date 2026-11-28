import pytest
from backend.app.models.document import DocumentChunk
from backend.app.extraction.claim_extractor import claim_extractor
from backend.app.extraction.enums import ClaimType, Polarity, Modality


def test_extract_claims_from_chunk():
    chunk = DocumentChunk(
        id="chunk-test-1",
        document_id="doc-test-1",
        source_id="src-test-1",
        chunk_index=0,
        text="The team completed the migration to PostgreSQL on schedule. However, latency has increased by 15%. Security audit was not approved.",
        token_count=20,
    )

    claims = claim_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-test-1",
        source_id="src-test-1",
        document_title="Migration Summary",
    )

    assert len(claims) >= 2
    # Check claim attributes
    completed_claim = next((c for c in claims if "completed" in c.original_text.lower()), None)
    assert completed_claim is not None
    assert completed_claim.polarity == Polarity.POSITIVE
    assert completed_claim.chunk_id == "chunk-test-1"
    assert len(completed_claim.evidence_references) > 0
    assert completed_claim.evidence_references[0].chunk_id == "chunk-test-1"

    # Check negative polarity
    neg_claim = next((c for c in claims if "not approved" in c.original_text.lower()), None)
    if neg_claim:
        assert neg_claim.polarity == Polarity.NEGATIVE


def test_claim_grounding_verification():
    chunk = DocumentChunk(
        id="chunk-test-2",
        document_id="doc-test-2",
        source_id="src-test-2",
        chunk_index=0,
        text="All customer accounts have been successfully verified.",
        token_count=7,
    )

    claims = claim_extractor.extract_from_chunk(
        chunk=chunk,
        document_id="doc-test-2",
        source_id="src-test-2",
        document_title="Verification Log",
    )

    assert len(claims) >= 1
    ev = claims[0].evidence_references[0]
    assert ev.start_position is not None
    assert ev.end_position is not None
    assert ev.start_position >= 0
    assert ev.end_position <= len(chunk.text)
    assert chunk.text[ev.start_position:ev.end_position] == ev.quoted_text
