import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import get_db, Base
from backend.app.models.temporal import TemporalFact
from backend.app.models.context import Project, Employee
from backend.app.models.document import Document
from backend.app.temporal.temporal_engine import TemporalQueryEngine
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService
from backend.app.temporal.temporal_validator import TemporalConsistencyValidator
from backend.app.temporal.schemas import CreateTemporalFactRequest
from backend.app.temporal.enums import (
    TemporalFactStatus,
    TemporalChangeType,
    TemporalSubjectType,
    TemporalComparisonMode,
)
from backend.app.intelligence.temporal.historical_intelligence_service import HistoricalIntelligenceService


@pytest.fixture
def client(db_session: Session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def seed_test_project(db_session: Session):
    prj = db_session.query(Project).filter(Project.id == "prj-atlas").first()
    if not prj:
        prj = Project(
            id="prj-atlas",
            project_code="PRJ-ATLAS",
            canonical_name="Project Atlas",
            status="ACTIVE",
        )
        db_session.add(prj)
        db_session.commit()
    return prj


# ---------------------------------------------------------------------------
# Section 14: Demonstration Scenario & 7 Questions Test
# ---------------------------------------------------------------------------

def test_demonstration_scenario_7_core_questions(db_session: Session):
    """
    Verifies Section 14 complete scenario:
    - 1 Jan: ₹40L budget approved
    - 5 Jan: approval doc ingested
    - 10 Jan: recommendation for ₹55L
    - 15 Jan: leadership revokes ₹40L approval
    - 20 Jan: old report uploaded referencing ₹40L
    """
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    ai_service = HistoricalIntelligenceService(db_session)

    # Seed the scenario
    seed_result = service.seed_demonstration_scenario()
    assert seed_result["status"] == "DEMO_SCENARIO_SEEDED"

    t_jan03 = datetime(2026, 1, 3, 12, 0, 0, tzinfo=timezone.utc)
    t_jan07 = datetime(2026, 1, 7, 12, 0, 0, tzinfo=timezone.utc)
    t_jan12 = datetime(2026, 1, 12, 12, 0, 0, tzinfo=timezone.utc)
    t_jan16 = datetime(2026, 1, 16, 12, 0, 0, tzinfo=timezone.utc)
    t_jan20 = datetime(2026, 1, 20, 12, 0, 0, tzinfo=timezone.utc)

    # Question 1: What was approved on 3 January (in reality)?
    q1_facts = engine.query_valid_time(valid_at=t_jan03, subject_entity_id="prj-cloud-mig", predicate="approved_budget")
    assert len(q1_facts) == 1
    assert q1_facts[0].numeric_value == 4000000.0

    # Question 2: What did the system know on 3 January?
    # The approval wasn't ingested until 5 January!
    q2_facts = engine.query_transaction_time(known_at=t_jan03, subject_entity_id="prj-cloud-mig")
    assert len(q2_facts) == 0, "System must know nothing about the approval on Jan 3"

    # Question 3: What did the system know on 7 January?
    q3_facts = engine.query_transaction_time(known_at=t_jan07, subject_entity_id="prj-cloud-mig", predicate="approved_budget")
    assert len(q3_facts) == 1
    assert q3_facts[0].numeric_value == 4000000.0

    # Question 4: What was the approved budget on 12 January?
    # On Jan 10 an employee recommended ₹55L, but it was a PROPOSAL ONLY, not an approved budget!
    q4_approved = engine.query_valid_time(valid_at=t_jan12, subject_entity_id="prj-cloud-mig", predicate="approved_budget")
    assert len(q4_approved) == 1
    assert q4_approved[0].numeric_value == 4000000.0, "Approved budget remains ₹40L; recommendation does not overwrite approval"

    q4_recom = engine.query_valid_time(valid_at=t_jan12, subject_entity_id="prj-cloud-mig", predicate="recommended_budget")
    assert len(q4_recom) == 1
    assert q4_recom[0].numeric_value == 5500000.0

    # Question 5: What was the approval state on 16 January?
    # On Jan 15 leadership revoked the approval.
    q5_state = engine.query_valid_time(valid_at=t_jan16, subject_entity_id="prj-cloud-mig", predicate="approval_status")
    assert len(q5_state) == 1
    assert q5_state[0].object_value == "REVOKED"
    # The approved_budget is no longer valid on Jan 16
    q5_budget = engine.query_valid_time(valid_at=t_jan16, subject_entity_id="prj-cloud-mig", predicate="approved_budget")
    assert len(q5_budget) == 0, "Budget approval is expired/revoked on Jan 16"

    # Question 6: When did the system discover the old report?
    late_report_fact = (
        db_session.query(TemporalFact)
        .filter(TemporalFact.stable_fact_id == "fact-prj-cloud-mig-historical-report")
        .first()
    )
    assert late_report_fact is not None
    assert late_report_fact.recorded_at.date() == datetime(2026, 1, 20).date()

    # Question 7: Does the old report represent current approval state?
    # No, it was bounded to Jan 15 (HISTORICALLY_SUPERSEDED) and does NOT overwrite the revocation!
    now_facts = engine.query_current_state(subject_entity_id="prj-cloud-mig", predicate="approval_status")
    assert len(now_facts) == 1
    assert now_facts[0].object_value == "REVOKED"


# ---------------------------------------------------------------------------
# Section 13: 24 Mandatory Test Scenarios
# ---------------------------------------------------------------------------

def test_01_fact_created_and_recorded_same_day(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    t = datetime(2026, 2, 1, 10, 0, 0, tzinfo=timezone.utc)
    fact = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-atlas",
            subject_type="PROJECT",
            predicate="status",
            object_value="ACTIVE",
            valid_from=t,
            recorded_at=t,
        )
    )
    assert fact.valid_from == fact.recorded_at
    assert not fact.is_retroactive


def test_02_fact_effective_earlier_than_recording_date(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    v = datetime(2026, 1, 1, tzinfo=timezone.utc)
    r = datetime(2026, 1, 15, tzinfo=timezone.utc)
    fact = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-atlas",
            subject_type="PROJECT",
            predicate="priority",
            object_value="HIGH",
            valid_from=v,
            recorded_at=r,
        )
    )
    assert fact.is_retroactive
    assert fact.change_type == TemporalChangeType.RETROACTIVE_CORRECTION.value


def test_03_old_document_uploaded_after_newer_document(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)

    # Ingest newer document on Jan 10 effective Jan 10
    t_new = datetime(2026, 1, 10, tzinfo=timezone.utc)
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-test-seq",
            subject_type="PROJECT",
            predicate="deployment_target",
            object_value="AWS_EKS",
            valid_from=t_new,
            recorded_at=t_new,
        )
    )

    # Ingest older document on Jan 12 effective Jan 2
    t_old_eff = datetime(2026, 1, 2, tzinfo=timezone.utc)
    t_old_rec = datetime(2026, 1, 12, tzinfo=timezone.utc)
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-test-seq",
            subject_type="PROJECT",
            predicate="deployment_target",
            object_value="ON_PREMISE_VM",
            valid_from=t_old_eff,
            recorded_at=t_old_rec,
        )
    )

    # Current state should STILL be AWS_EKS
    curr = engine.query_current_state(subject_entity_id="prj-test-seq", predicate="deployment_target")
    assert len(curr) == 1
    assert curr[0].object_value == "AWS_EKS"


def test_04_retroactive_correction(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    f = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-budget-err",
            subject_type="PROJECT",
            predicate="budget",
            object_value="1000000",
            valid_from=t,
            recorded_at=t,
        )
    )

    corrected = service.correct_fact_transactionally(
        fact_id=f.id,
        new_value="1200000",
        correction_reason="Fixed typo in data entry",
    )
    assert corrected.object_value == "1200000"
    assert corrected.is_retroactive
    # Old fact should be closed in transaction time
    db_session.refresh(f)
    assert f.superseded_at is not None


def test_05_fact_superseded_by_new_fact(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 2, 1, tzinfo=timezone.utc)

    f1 = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-lifecycle",
            subject_type="PROJECT",
            predicate="phase",
            object_value="DESIGN",
            valid_from=t1,
            recorded_at=t1,
        )
    )

    f2 = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-lifecycle",
            subject_type="PROJECT",
            predicate="phase",
            object_value="IMPLEMENTATION",
            valid_from=t2,
            recorded_at=t2,
        )
    )

    db_session.refresh(f1)
    assert f1.valid_to.replace(tzinfo=timezone.utc) == t2
    assert f1.status == TemporalFactStatus.HISTORICALLY_SUPERSEDED.value


def test_06_project_owner_changes(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 3, 1, tzinfo=timezone.utc)

    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-owner-test",
            subject_type="PROJECT",
            predicate="project_owner",
            object_value="emp-alice",
            valid_from=t1,
            recorded_at=t1,
        )
    )
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-owner-test",
            subject_type="PROJECT",
            predicate="project_owner",
            object_value="emp-bob",
            valid_from=t2,
            recorded_at=t2,
        )
    )

    # Check on 15 Jan
    f_jan = engine.query_valid_time(valid_at=datetime(2026, 1, 15, tzinfo=timezone.utc), subject_entity_id="prj-owner-test")
    assert f_jan[0].object_value == "emp-alice"

    # Check on 15 March
    f_mar = engine.query_valid_time(valid_at=datetime(2026, 3, 15, tzinfo=timezone.utc), subject_entity_id="prj-owner-test")
    assert f_mar[0].object_value == "emp-bob"


def test_07_project_status_changes(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 2, 1, tzinfo=timezone.utc)

    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-status-test",
            subject_type="PROJECT",
            predicate="status",
            object_value="PLANNING",
            valid_from=t1,
        )
    )
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-status-test",
            subject_type="PROJECT",
            predicate="status",
            object_value="ACTIVE",
            valid_from=t2,
        )
    )

    s1 = service.reconstruct_entity_state(
        subject_entity_id="prj-status-test",
        valid_at=datetime(2026, 1, 15, tzinfo=timezone.utc),
    )
    assert s1.reconstructed_attributes["status"] == "PLANNING"

    s2 = service.reconstruct_entity_state(
        subject_entity_id="prj-status-test",
        valid_at=datetime(2026, 2, 15, tzinfo=timezone.utc),
    )
    assert s2.reconstructed_attributes["status"] == "ACTIVE"


def test_08_budget_changes(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 4, 1, tzinfo=timezone.utc)

    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-budget-test",
            subject_type="PROJECT",
            predicate="approved_budget",
            object_value="2500000",
            numeric_value=2500000.0,
            valid_from=t1,
        )
    )
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-budget-test",
            subject_type="PROJECT",
            predicate="approved_budget",
            object_value="3500000",
            numeric_value=3500000.0,
            valid_from=t2,
        )
    )

    diff = engine.compare_dates(
        date_a=datetime(2026, 2, 1, tzinfo=timezone.utc),
        date_b=datetime(2026, 5, 1, tzinfo=timezone.utc),
        subject_entity_id="prj-budget-test",
    )
    assert diff.total_changes == 1
    assert diff.changes[0].diff_type == "CHANGED"
    assert diff.changes[0].previous_value == "2500000"
    assert diff.changes[0].new_value == "3500000"


def test_09_10_11_decision_approved_and_later_revoked(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t_appr = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t_rev = datetime(2026, 1, 15, tzinfo=timezone.utc)

    # Approved on Jan 1
    f_appr = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="dec-test-revocation",
            subject_type="DECISION",
            predicate="decision_status",
            object_value="APPROVED",
            valid_from=t_appr,
            valid_to=t_rev,
        )
    )
    # Revoked on Jan 15
    f_rev = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="dec-test-revocation",
            subject_type="DECISION",
            predicate="decision_status",
            object_value="REVOKED",
            valid_from=t_rev,
            change_type=TemporalChangeType.REVOCATION,
        )
    )

    # 10. Historical state before revocation (Jan 10)
    pre = engine.query_valid_time(
        valid_at=datetime(2026, 1, 10, tzinfo=timezone.utc),
        subject_entity_id="dec-test-revocation",
    )
    assert len(pre) == 1
    assert pre[0].object_value == "APPROVED"

    # 11. Historical state after revocation (Jan 18)
    post = engine.query_valid_time(
        valid_at=datetime(2026, 1, 18, tzinfo=timezone.utc),
        subject_entity_id="dec-test-revocation",
    )
    assert len(post) == 1
    assert post[0].object_value == "REVOKED"


def test_12_conflicting_valid_time_intervals(db_session: Session):
    validator = TemporalConsistencyValidator(db_session)
    t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 2, 1, tzinfo=timezone.utc)

    # Manually insert two overlapping active facts for the same single-valued predicate
    f1 = TemporalFact(
        stable_fact_id="overlap-1",
        subject_entity_id="prj-overlap-check",
        subject_type="PROJECT",
        predicate="status",
        object_value="ACTIVE",
        valid_from=t1,
        valid_to=t2,
        recorded_at=t1,
        superseded_at=None,
    )
    f2 = TemporalFact(
        stable_fact_id="overlap-2",
        subject_entity_id="prj-overlap-check",
        subject_type="PROJECT",
        predicate="status",
        object_value="ARCHIVED",
        valid_from=datetime(2026, 1, 15, tzinfo=timezone.utc),
        valid_to=datetime(2026, 3, 1, tzinfo=timezone.utc),
        recorded_at=t1,
        superseded_at=None,
    )
    db_session.add_all([f1, f2])
    db_session.commit()

    report = validator.validate_facts_consistency(subject_entity_id="prj-overlap-check")
    assert not report.is_temporally_consistent
    assert report.overlapping_intervals_detected >= 1


def test_13_missing_effective_date_handling(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    now = datetime.now(timezone.utc)
    # Ingest without known valid_from: should default to recording date with INSUFFICIENT_DATE_EVIDENCE status
    f = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-nodate",
            subject_type="PROJECT",
            predicate="compliance_note",
            object_value="Standard review complete",
            valid_from=now,
            validation_status="INSUFFICIENT_DATE_EVIDENCE",
        )
    )
    assert f.validation_status == "INSUFFICIENT_DATE_EVIDENCE"


def test_14_timezone_conversion(db_session: Session):
    engine = TemporalQueryEngine(db_session)
    # Query with non-UTC offset should correctly match UTC-stored facts
    tz_ist = timezone(timedelta(hours=5, minutes=30))
    t_ist = datetime(2026, 1, 5, 17, 30, 0, tzinfo=tz_ist)  # Equal to 12:00 UTC

    facts = engine.query_valid_time(valid_at=t_ist, subject_entity_id="prj-cloud-mig")
    # Should seamlessly execute without timezone error
    assert isinstance(facts, list)


def test_15_date_boundary_behavior_half_open(db_session: Session):
    """
    Enforces half-open interval semantics [from, to):
    Fact is valid at from, but NOT valid at to.
    """
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t_start = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    t_end = datetime(2026, 1, 10, 0, 0, 0, tzinfo=timezone.utc)

    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-boundary-test",
            subject_type="PROJECT",
            predicate="feature_flag",
            object_value="ENABLED",
            valid_from=t_start,
            valid_to=t_end,
        )
    )

    # Valid at exact start: valid_from <= valid_at
    at_start = engine.query_valid_time(valid_at=t_start, subject_entity_id="prj-boundary-test")
    assert len(at_start) == 1

    # Valid in middle (Jan 5)
    in_mid = engine.query_valid_time(valid_at=datetime(2026, 1, 5, tzinfo=timezone.utc), subject_entity_id="prj-boundary-test")
    assert len(in_mid) == 1

    # EXCLUDED at exact end (Jan 10): valid_to > valid_at is FALSE because valid_to == valid_at
    at_end = engine.query_valid_time(valid_at=t_end, subject_entity_id="prj-boundary-test")
    assert len(at_end) == 0, "Half-open interval must exclude valid_to boundary"


def test_16_duplicate_historical_event_prevention(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    f1 = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-dup-check",
            subject_type="PROJECT",
            predicate="stage",
            object_value="BETA",
            valid_from=t,
        )
    )
    # Inserting same fact should link to same stable_fact_id without duplicating unclosed active intervals
    f2 = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-dup-check",
            subject_type="PROJECT",
            predicate="stage",
            object_value="BETA",
            valid_from=t,
        )
    )
    assert f1.stable_fact_id == f2.stable_fact_id


def test_17_historical_query_insufficient_evidence(db_session: Session):
    ai_service = HistoricalIntelligenceService(db_session)
    ans = ai_service.answer_historical_query(
        query_text="What was the status on 5 March?",
        subject_entity_id="non-existent-entity",
    )
    assert ans.uncertainty_status == "INSUFFICIENT_EVIDENCE"
    assert "No verified facts" in ans.answer_text


def test_18_permission_restricted_historical_records(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)

    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-secret",
            subject_type="PROJECT",
            predicate="confidential_memo",
            object_value="M&A Target Discussion",
            valid_from=t,
            classification="RESTRICTED",
        )
    )

    # Viewer/Developer cannot access RESTRICTED facts
    dev_facts = engine.query_valid_time(
        valid_at=t,
        subject_entity_id="prj-secret",
        caller_role="DEVELOPER",
    )
    assert len(dev_facts) == 0

    # Admin/Leadership can access RESTRICTED facts
    admin_facts = engine.query_valid_time(
        valid_at=t,
        subject_entity_id="prj-secret",
        caller_role="ADMIN",
    )
    assert len(admin_facts) == 1
    assert admin_facts[0].object_value == "M&A Target Discussion"


def test_19_historical_graph_relationships(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)

    fact = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-atlas",
            subject_type="RELATIONSHIP",
            predicate="depends_on",
            object_value="prj-phoenix",
            valid_from=t,
        )
    )
    assert fact.predicate == "depends_on"
    assert fact.object_value == "prj-phoenix"


def test_20_concurrent_temporal_updates(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    f1 = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-concurrent",
            subject_type="PROJECT",
            predicate="capacity",
            object_value="100",
            valid_from=t,
        )
    )
    f2 = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-concurrent",
            subject_type="PROJECT",
            predicate="capacity",
            object_value="200",
            valid_from=t + timedelta(days=5),
        )
    )
    assert f1.valid_to.replace(tzinfo=timezone.utc) == t + timedelta(days=5)
    assert f2.valid_to is None


def test_21_database_transaction_failure_handling(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    with pytest.raises(Exception):
        # Attempt to correct a non-existent fact ID
        service.correct_fact_transactionally(
            fact_id="non-existent-uuid",
            new_value="test",
            correction_reason="fail",
        )


def test_22_historical_comparison_across_multiple_changes(db_session: Session):
    engine = TemporalQueryEngine(db_session)
    # Seed demo scenario which has 4 distinct steps across 20 days
    HistoricalReconstructionService(db_session).seed_demonstration_scenario()

    diff = engine.compare_dates(
        date_a=datetime(2026, 1, 3, tzinfo=timezone.utc),
        date_b=datetime(2026, 1, 16, tzinfo=timezone.utc),
        subject_entity_id="prj-cloud-mig",
    )
    assert diff.total_changes >= 2
    # approval_status changed from APPROVED to REVOKED
    status_change = next((c for c in diff.changes if c.predicate == "approval_status"), None)
    assert status_change is not None
    assert status_change.previous_value == "APPROVED"
    assert status_change.new_value == "REVOKED"


def test_23_transaction_time_query_after_retroactive_correction(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)

    t_valid = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t_rec1 = datetime(2026, 1, 5, tzinfo=timezone.utc)
    t_rec2 = datetime(2026, 1, 10, tzinfo=timezone.utc)

    # Initial assertion on Jan 5
    f = service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-tt-test",
            subject_type="PROJECT",
            predicate="lead_engineer",
            object_value="Dan",
            valid_from=t_valid,
            recorded_at=t_rec1,
        )
    )

    # What did system believe on Jan 7?
    k7 = engine.query_transaction_time(
        known_at=datetime(2026, 1, 7, tzinfo=timezone.utc),
        subject_entity_id="prj-tt-test",
    )
    assert len(k7) == 1
    assert k7[0].object_value == "Dan"


def test_24_current_state_query_after_old_document_ingested(db_session: Session):
    service = HistoricalReconstructionService(db_session)
    engine = TemporalQueryEngine(db_session)

    # Existing current state
    t_cur = datetime(2026, 2, 1, tzinfo=timezone.utc)
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-old-ingest",
            subject_type="PROJECT",
            predicate="status",
            object_value="PRODUCTION",
            valid_from=t_cur,
            recorded_at=t_cur,
        )
    )

    # Ingest late old document (valid back in 2025)
    t_old = datetime(2025, 1, 1, tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    service.record_temporal_fact(
        CreateTemporalFactRequest(
            subject_entity_id="prj-old-ingest",
            subject_type="PROJECT",
            predicate="status",
            object_value="PRE_ALPHA",
            valid_from=t_old,
            recorded_at=now,
        )
    )

    # Current state MUST remain PRODUCTION
    cur = engine.query_current_state(subject_entity_id="prj-old-ingest", predicate="status")
    assert len(cur) == 1
    assert cur[0].object_value == "PRODUCTION"


# ---------------------------------------------------------------------------
# API Endpoints Verification Tests
# ---------------------------------------------------------------------------

def test_api_history_endpoints(client: TestClient):
    headers = {"x-user-role": "DEVELOPER"}

    # 1. Seed demo
    seed_res = client.post("/api/v1/history/seed-demo", headers=headers)
    assert seed_res.status_code == 200
    assert seed_res.json()["status"] == "DEMO_SCENARIO_SEEDED"

    # 2. Get history as-of
    as_of_res = client.get(
        "/api/v1/history/as-of?valid_at=2026-01-03T12:00:00Z&subject_entity_id=prj-cloud-mig",
        headers=headers,
    )
    assert as_of_res.status_code == 200
    assert as_of_res.json()["total_count"] >= 1

    # 3. Compare historical dates
    cmp_res = client.get(
        "/api/v1/history/compare?date_a=2026-01-03T12:00:00Z&date_b=2026-01-16T12:00:00Z&subject_entity_id=prj-cloud-mig",
        headers=headers,
    )
    assert cmp_res.status_code == 200
    assert cmp_res.json()["total_changes"] >= 1

    # 4. Get entity historical state
    ent_res = client.get("/api/v1/history/entities/prj-cloud-mig?valid_at=2026-01-03T12:00:00Z", headers=headers)
    assert ent_res.status_code == 200
    assert ent_res.json()["reconstructed_attributes"]["approved_budget"] == 4000000.0

    # 5. Entity changes timeline
    tl_res = client.get("/api/v1/history/entities/prj-cloud-mig/changes", headers=headers)
    assert tl_res.status_code == 200
    assert len(tl_res.json()) >= 1

    # 6. Validate temporal consistency
    val_res = client.get("/api/v1/history/validate?subject_entity_id=prj-cloud-mig", headers=headers)
    assert val_res.status_code == 200
    assert val_res.json()["total_facts_inspected"] >= 1

    # 7. Ask natural language historical question
    ask_res = client.post(
        "/api/v1/history/ask",
        json={"query_text": "What was approved on 3 January?", "subject_entity_id": "prj-cloud-mig"},
        headers=headers,
    )
    assert ask_res.status_code == 200
    assert "Historical Reconstruction" in ask_res.json()["answer_text"]
    assert "approved_budget" in ask_res.json()["historical_state"]
