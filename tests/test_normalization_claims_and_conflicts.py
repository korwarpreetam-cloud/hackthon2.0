import pytest
from backend.app.models.normalization import NormalizedClaim, ConflictCandidate
from backend.app.normalization.claim_normalization.claim_normalizer import ClaimNormalizer
from backend.app.normalization.conflict_detection.conflict_candidate_detector import ConflictCandidateDetector
from backend.app.normalization.enums import ClaimNormalizationStatus, ConflictCategory, ConflictStatus


def test_claim_fingerprint_deduplication(db_session):
    """Test identical claims are deduplicated via deterministic fingerprinting."""
    normalizer = ClaimNormalizer(db_session)

    c1, is_new1, conf1 = normalizer.normalize_claim(
        raw_claim_text="Project Alpha allocated $100,000 budget",
        subject_canonical_id="entity-alpha",
        predicate="allocated_budget",
        raw_object_value="$100,000",
        temporal_anchor="FY2025",
        document_id="doc-1",
    )
    assert is_new1 is True
    assert conf1 is None
    assert c1.object_numeric_value == 100000.0
    assert c1.object_unit == "USD"

    # Ingest duplicate from doc-2
    c2, is_new2, conf2 = normalizer.normalize_claim(
        raw_claim_text="Project Alpha allocated $100,000 budget",
        subject_canonical_id="entity-alpha",
        predicate="allocated_budget",
        raw_object_value="$100,000",
        temporal_anchor="FY2025",
        document_id="doc-2",
    )
    assert is_new2 is False
    assert c2.id == c1.id
    assert conf2 is None


def test_claim_unit_and_lakh_normalization(db_session):
    """Test Indian numbering system (lakh, crore) and unit normalization."""
    normalizer = ClaimNormalizer(db_session)

    c1, _, _ = normalizer.normalize_claim(
        raw_claim_text="Server cost is ₹50 lakh",
        subject_canonical_id="entity-server",
        predicate="has_cost",
        raw_object_value="₹50 lakh",
        document_id="doc-1",
    )
    assert c1.object_numeric_value == 5000000.0
    assert c1.object_unit == "INR"


def test_value_conflict_candidate_detection(db_session):
    """Test conflicting values for same subject/predicate/year are flagged as conflict candidate."""
    normalizer = ClaimNormalizer(db_session)
    detector = ConflictCandidateDetector(db_session)

    c1, is_new1, _ = normalizer.normalize_claim(
        raw_claim_text="Project Orion budget is $200,000",
        subject_canonical_id="entity-orion",
        predicate="budget",
        raw_object_value="$200,000",
        temporal_anchor="2025",
        document_id="doc-1",
    )

    c2, is_new2, conf_cand = normalizer.normalize_claim(
        raw_claim_text="Project Orion budget is $150,000",
        subject_canonical_id="entity-orion",
        predicate="budget",
        raw_object_value="$150,000",
        temporal_anchor="2025",
        document_id="doc-2",
    )

    assert is_new2 is True
    assert conf_cand is not None
    assert c2.normalization_status == ClaimNormalizationStatus.CONFLICTING_VALUE.value

    conflict = detector.register_value_conflict(
        primary_claim=c2,
        conflicting_claim=conf_cand,
        document_id="doc-2",
    )
    assert conflict.category == ConflictCategory.VALUE_CONFLICT.value
    assert conflict.status == ConflictStatus.DETECTED.value


def test_temporal_evolution_vs_contradiction(db_session):
    """Test that different temporal anchors are categorized as temporal difference, not error."""
    detector = ConflictCandidateDetector(db_session)
    normalizer = ClaimNormalizer(db_session)

    c1, _, _ = normalizer.normalize_claim(
        raw_claim_text="Team headcount is 10 in Q1",
        subject_canonical_id="entity-team",
        predicate="headcount",
        raw_object_value="10",
        temporal_anchor="Q1 2025",
        document_id="doc-1",
    )
    c2, _, _ = normalizer.normalize_claim(
        raw_claim_text="Team headcount is 15 in Q2",
        subject_canonical_id="entity-team",
        predicate="headcount",
        raw_object_value="15",
        temporal_anchor="Q2 2025",
        document_id="doc-2",
    )

    conflict = detector.register_value_conflict(
        primary_claim=c2,
        conflicting_claim=c1,
        document_id="doc-2",
    )
    assert conflict.category == ConflictCategory.TEMPORAL_DIFFERENCE.value
    assert conflict.status == ConflictStatus.TEMPORAL_EVOLUTION.value
