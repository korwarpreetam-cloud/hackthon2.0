import pytest
from backend.app.normalization.schemas import ConflictCandidateRecord, NormalizedClaimRecord
from backend.app.validation.contradictions.contradiction_detection_service import ContradictionDetectionService
from backend.app.validation.enums import ContradictionOutcome


def test_contradiction_multi_currency_safeguard(db_session):
    """Test that monetary values in different currencies cannot be compared without FX basis."""
    service = ContradictionDetectionService(db_session)

    candidate = ConflictCandidateRecord(
        conflict_candidate_id="conf-curr-1",
        conflict_category="VALUE_CONFLICT",
        involved_record_ids=["claim-usd", "claim-inr"],
        description="Budget values differ: $100,000 vs ₹80 lakh",
    )

    claim_usd = NormalizedClaimRecord(
        normalized_claim_id="claim-usd",
        canonical_claim_text="Budget is $100,000",
        normalized_predicate="budget",
        normalized_object="100,000",
        normalized_value="100000",
        normalized_unit="USD",
        claim_fingerprint="fp_usd",
    )
    claim_inr = NormalizedClaimRecord(
        normalized_claim_id="claim-inr",
        canonical_claim_text="Budget is ₹80 lakh",
        normalized_predicate="budget",
        normalized_object="8,000,000",
        normalized_value="8000000",
        normalized_unit="INR",
        claim_fingerprint="fp_inr",
    )

    claims_map = {"claim-usd": claim_usd, "claim-inr": claim_inr}

    # 1. Without FX rate -> must be UNIT_OR_CURRENCY_DIFFERENCE
    res_no_fx = service.evaluate_contradiction_candidate(
        candidate=candidate,
        claims_map=claims_map,
        fx_rates=None,
    )
    assert res_no_fx.outcome == ContradictionOutcome.UNIT_OR_CURRENCY_DIFFERENCE
    assert res_no_fx.is_genuine_contradiction is False
    assert "without an explicitly selected FX conversion basis" in res_no_fx.explanation

    # 2. With explicit FX rate -> converts and compares accurately
    fx_rates = {"USD_INR": 83.0}
    res_with_fx = service.evaluate_contradiction_candidate(
        candidate=candidate,
        claims_map=claims_map,
        fx_rates=fx_rates,
    )
    # $100k at 83 = ₹83 lakh vs ₹80 lakh -> within 5% tolerance
    assert res_with_fx.outcome == ContradictionOutcome.CONFIRMED_CONTRADICTION
    assert res_with_fx.is_genuine_contradiction is True


def test_contradiction_temporal_update_not_contradiction(db_session):
    """Test that differing values across distinct time periods are classified as TEMPORAL_UPDATE."""
    service = ContradictionDetectionService(db_session)

    candidate = ConflictCandidateRecord(
        conflict_candidate_id="conf-temp-1",
        conflict_category="TEMPORAL_DIFFERENCE",
        involved_record_ids=["claim-q1", "claim-q2"],
        description="Headcount change: 50 in Q1 vs 60 in Q2",
    )

    claim_q1 = NormalizedClaimRecord(
        normalized_claim_id="claim-q1",
        canonical_claim_text="Headcount is 50 in Q1",
        normalized_predicate="headcount",
        normalized_object="50",
        normalized_value="50",
        normalized_time="Q1 2025",
        claim_fingerprint="fp_q1",
    )
    claim_q2 = NormalizedClaimRecord(
        normalized_claim_id="claim-q2",
        canonical_claim_text="Headcount is 60 in Q2",
        normalized_predicate="headcount",
        normalized_object="60",
        normalized_value="60",
        normalized_time="Q2 2025",
        claim_fingerprint="fp_q2",
    )

    claims_map = {"claim-q1": claim_q1, "claim-q2": claim_q2}
    res = service.evaluate_contradiction_candidate(candidate, claims_map)

    assert res.outcome == ContradictionOutcome.TEMPORAL_UPDATE
    assert res.is_genuine_contradiction is False
    assert "distinct temporal periods" in res.explanation
