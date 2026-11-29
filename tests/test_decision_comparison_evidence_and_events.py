"""
Comprehensive End-to-End Tests for Decision Comparison:
Covers:
- Comparing multiple decision versions & lifecycle states (proposed, approved, implemented, rejected, superseded, revoked)
- Unapproved suggestions vs authorized approvals with rationale & authority validation
- Later superseding / reversed decisions with conflicting evidence warnings
- Accurate event history: proposal, discussion, approval, implementation, amendment, reversal, supersession
- Valid/effective time vs recorded/known time, including explicit labeling of ambiguous/missing dates
- Provenance linking: source document, version, exact supporting quote, source location
- Labeling of missing evidence
- Authorization and RBAC scoping: restricted confidential evidence withheld from junior user personas
"""

import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import SessionLocal
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.decision_history import DecisionHistory
from backend.app.models.document import Document
from backend.app.models.validation import EvidenceVerification
from backend.app.models.knowledge_store import KnowledgeEvidenceLink
from backend.app.decisions.decision_service import DecisionManagementService
from backend.app.decisions.enums import DecisionLifecycleStatus, AuthorityValidationOutcome


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client():
    return TestClient(app)


def test_decision_comparison_multiple_versions_and_states(db_session: Session):
    """Verify comparing decisions with differing lifecycle states (APPROVED vs PROPOSED vs REVOKED)."""
    svc = DecisionManagementService(db_session)
    # Compare Phoenix approved decision with Dave's unapproved suggestion
    res = svc.compare_decisions(
        decision_ids=["dec-phx-release-final", "dec-phx-release-wed"],
        caller_role="TECH_LEAD",
    )

    assert res.total_compared == 2
    assert len(res.decisions) == 2

    d_approved = next(d for d in res.decisions if d.id == "dec-phx-release-final")
    d_proposed = next(d for d in res.decisions if d.id == "dec-phx-release-wed")

    # 1. Lifecycle status
    assert d_approved.lifecycle_status == "APPROVED"
    assert d_proposed.lifecycle_status == "PROPOSED"

    # 2. Authority validation status
    assert d_approved.authority_status == AuthorityValidationOutcome.AUTHORIZED_APPROVER.value
    assert d_proposed.authority_status == "APPROVER_AUTHORITY_UNVERIFIED"

    # 3. Differences detected
    diff_fields = [d.field for d in res.differences]
    assert "lifecycle_status" in diff_fields
    assert "authority_status" in diff_fields


def test_decision_comparison_approval_with_rationale_and_provenance(db_session: Session):
    """Verify proposal vs approval event sequence, rationales, and exact supporting quotes."""
    svc = DecisionManagementService(db_session)
    res = svc.compare_decisions(
        decision_ids=["dec-phx-release-final"],
        caller_role="ADMIN",
    )

    assert len(res.decisions) == 1
    node = res.decisions[0]

    # Verify event history contains both PROPOSAL and APPROVAL
    event_types = [e.event_type for e in node.events]
    assert "PROPOSAL" in event_types
    assert "APPROVAL" in event_types

    # Verify supporting evidence has exact quote and document name
    assert len(node.supporting_evidence) > 0
    ev = node.supporting_evidence[0]
    assert ev.source_document_name is not None
    assert "Tuesday, November 17, 2026" in (ev.exact_quote or "")
    assert ev.validation_status == "SUPPORTED"


def test_decision_comparison_superseding_and_reversal_events(db_session: Session):
    """Verify that a revoked/superseded decision captures the reversal/supersession event and conflict flags."""
    svc = DecisionManagementService(db_session)
    # dec-1ef7cf5d5de8 is Cloud Migration Phase 1 Budget (REVOKED)
    res = svc.compare_decisions(
        decision_ids=["dec-1ef7cf5d5de8", "dec-5886150cf4b5"],
        caller_role="ADMIN",
    )

    assert res.total_compared == 2
    revoked = next((d for d in res.decisions if d.id == "dec-1ef7cf5d5de8"), None)
    assert revoked is not None
    assert revoked.lifecycle_status == "REVOKED"
    assert revoked.has_conflicts is True

    # Check that events trace PROPOSAL -> APPROVAL -> REVERSAL
    event_types = [e.event_type for e in revoked.events]
    assert "REVERSAL" in event_types


def test_decision_comparison_missing_evidence_and_unknown_dates(db_session: Session):
    """Verify that decisions lacking documents or valid dates are labeled explicitly without invention."""
    svc = DecisionManagementService(db_session)
    # Create temporary canonical decision with no source doc and no effective date
    temp_dec = CanonicalDecision(
        id="dec-temp-no-evidence-test",
        title="Experimental Unrecorded Suggestion",
        canonical_decision_text="Suggestion without any attached document or explicit effective date.",
        stated_status="PROPOSED",
        decision_status="PROPOSED",
        authority_status="PROPOSAL_ONLY",
        classification="INTERNAL",
        source_document_id=None,
        supporting_evidence_ids=[],
        effective_date=None,
        decided_date=None,
    )
    db_session.add(temp_dec)
    db_session.commit()

    try:
        res = svc.compare_decisions(
            decision_ids=["dec-temp-no-evidence-test"],
            caller_role="INTERNAL_USER",
        )

        assert len(res.decisions) == 1
        d = res.decisions[0]
        assert d.valid_time_label == "Unknown Date"
        assert len(d.supporting_evidence) > 0
        assert d.supporting_evidence[0].is_missing_evidence is True
        assert d.supporting_evidence[0].validation_status == "UNVERIFIED"
    finally:
        db_session.delete(temp_dec)
        db_session.commit()


def test_decision_comparison_rbac_confidential_withheld_from_junior_analyst(client: TestClient):
    """Verify that CONFIDENTIAL decision (Project Atlas Snowflake Budget) is withheld from Junior Analyst."""
    # 1. Tech lead / Admin can see confidential Atlas decision
    res_lead = client.get(
        "/api/v1/decisions/compare?ids=dec-atl-snowflake-45l&ids=dec-phx-release-final",
        headers={"X-User-Role": "ADMIN"},
    )
    assert res_lead.status_code == 200
    data_lead = res_lead.json()
    assert data_lead["total_compared"] == 2
    assert data_lead["restricted_count"] == 0

    # 2. Junior Analyst (JUNIOR_ANALYST or INTERNAL_USER) cannot see CONFIDENTIAL decision
    res_jr = client.get(
        "/api/v1/decisions/compare?ids=dec-atl-snowflake-45l&ids=dec-phx-release-final",
        headers={"X-User-Role": "JUNIOR_ANALYST"},
    )
    assert res_jr.status_code == 200
    data_jr = res_jr.json()
    # dec-atl-snowflake-45l is CONFIDENTIAL; junior analyst is limited to PUBLIC/INTERNAL
    assert data_jr["total_compared"] == 1
    assert data_jr["restricted_count"] == 1
    assert data_jr["decisions"][0]["id"] == "dec-phx-release-final"


def test_decision_comparison_api_endpoint_end_to_end(client: TestClient):
    """Test GET /api/v1/decisions/compare endpoint with query parameters."""
    res = client.get(
        "/api/v1/decisions/compare?ids=dec-phx-release-final&ids=dec-phx-release-wed",
        headers={"X-User-Role": "TECH_LEAD"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "decisions" in data
    assert "differences" in data
    assert "timeline" in data
    assert len(data["decisions"]) == 2
    assert len(data["timeline"]) >= 2
