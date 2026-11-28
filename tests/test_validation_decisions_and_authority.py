import pytest
from backend.app.models.context import Employee
from backend.app.models.validation import AuthorityPolicy
from backend.app.normalization.schemas import CanonicalDecisionRecord
from backend.app.validation.decisions.decision_validation_service import DecisionValidationService
from backend.app.validation.enums import ApprovalValidationOutcome


def test_decision_authority_validation_and_unauthorized(db_session):
    """Test evaluating approver authority against configured authority policies."""
    # Seed employee: Staff Engineer
    emp = Employee(
        id="emp-alex-staff",
        employee_id="EMP-ALEX",
        canonical_name="Alex Morgan",
        email="alex@company.com",
        department="Engineering",
        role_title="Staff Software Engineer",
    )
    # Seed policy: requires VP role
    policy = AuthorityPolicy(
        id="pol-vp-budget",
        policy_name="VP Budget Approval Policy",
        required_role="Vice President",
        max_financial_limit=1000000.0,
    )
    db_session.add(emp)
    db_session.add(policy)
    db_session.commit()

    service = DecisionValidationService(db_session)

    dec = CanonicalDecisionRecord(
        canonical_decision_id="dec-budget-1",
        canonical_subject_id=emp.id,
        normalized_action="APPROVE",
        normalized_decision_description="Approved $500,000 budget for Project Titan",
        stated_status="APPROVED_AS_STATED",
    )

    res = service.validate_decision(dec, [])
    # Approver lacks VP role -> APPROVER_UNAUTHORIZED
    assert res.approval_status == ApprovalValidationOutcome.APPROVAL_VERIFIED
    assert res.authority_status == ApprovalValidationOutcome.APPROVER_UNAUTHORIZED


def test_decision_cycle_detection(db_session):
    """Test detection of circular decision supersession/reversal chains (A -> B -> C -> A)."""
    service = DecisionValidationService(db_session)

    d1 = CanonicalDecisionRecord(
        canonical_decision_id="dec-A",
        normalized_action="APPROVE",
        normalized_decision_description="Decision A",
        stated_status="APPROVED",
        decision_version_ids=["dec-C"],  # A points to C
    )
    d2 = CanonicalDecisionRecord(
        canonical_decision_id="dec-B",
        normalized_action="REVERSE",
        normalized_decision_description="Decision B reverses A",
        stated_status="REVERSED",
        decision_version_ids=["dec-A"],  # B points to A
    )
    d3 = CanonicalDecisionRecord(
        canonical_decision_id="dec-C",
        normalized_action="REVERSE",
        normalized_decision_description="Decision C reverses B",
        stated_status="REVERSED",
        decision_version_ids=["dec-B"],  # C points to B -> Cycle!
    )

    dec_map = {"dec-A": d1, "dec-B": d2, "dec-C": d3}

    res_a = service.validate_decision(d1, [], all_decisions_map=dec_map)
    assert res_a.cycle_detected is True
    assert res_a.decision_history_valid is False
    assert "Circular decision supersession detected" in res_a.explanation
