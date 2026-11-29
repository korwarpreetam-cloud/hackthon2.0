import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.models.document import Document
from backend.app.models.context import Project, DocumentAccessPolicy
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeEvidenceLink,
    KnowledgeRelationship,
)
from backend.app.models.temporal import TemporalFact
from backend.app.models.security import UserAccount
from backend.app.security.auth_service import AuthenticationService, hash_password
from backend.app.intelligence.temporal.historical_intelligence_service import HistoricalIntelligenceService
from backend.app.intelligence.search.search_engine import IntelligenceSearchService
from backend.app.intelligence.search.schemas import IntelligenceSearchRequest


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
def judging_scenario(db_session: Session):
    """
    Deterministic End-to-End Judging Story:
    - T1 (Day 1): Friday release proposed for Project Phoenix.
    - T2 (Day 5): Review board approves Tuesday release with documented rationale (DB migration freeze).
    - T3 (Day 8): Later conflicting suggestion ("Wednesday") is present but unapproved (PROPOSED).
    - Restricted source: Sensitive CVE-2026-9999 security audit rationale marked RESTRICTED.
    """
    auth = AuthenticationService(db_session)
    cleared_user = UserAccount(
        id="usr-judge-cleared",
        username="cleared_lead",
        email="lead@acme.corp",
        password_hash=hash_password("Pass123!"),
        full_name="Cleared Release Lead",
        role="EXECUTIVE",
        organization_id="org-acme-corp",
        department="Engineering",
        is_active=True,
    )
    unprivileged_user = UserAccount(
        id="usr-judge-emp",
        username="new_employee",
        email="new_emp@acme.corp",
        password_hash=hash_password("Pass123!"),
        full_name="New Employee",
        role="EMPLOYEE",
        organization_id="org-acme-corp",
        department="Product",
        is_active=True,
    )
    db_session.add_all([cleared_user, unprivileged_user])

    t1 = datetime(2025, 10, 1, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2025, 10, 5, 12, 0, tzinfo=timezone.utc)
    t3 = datetime(2025, 10, 8, 12, 0, tzinfo=timezone.utc)

    prj = Project(
        id="prj-phoenix-rel",
        project_code="PRJ-PHX",
        canonical_name="Project Phoenix",
        status="ACTIVE",
    )
    doc_review = Document(
        id="doc-phx-review",
        source_id="PHX-REV-01",
        source_type="MEETING",
        title="Phoenix Release Review Minutes",
        original_filename="phx_review.txt",
        mime_type="text/plain",
        file_size=512,
        content_hash="hash-phx-rev",
        raw_text="Friday release was proposed initially. Review board approved Tuesday release to avoid Friday DB migration freeze.",
        cleaned_text="Friday release was proposed initially. Review board approved Tuesday release to avoid Friday DB migration freeze.",
    )
    doc_restricted = Document(
        id="doc-phx-sec-restricted",
        source_id="PHX-SEC-99",
        source_type="MANUAL_UPLOAD",
        title="Restricted Phoenix Zero-Day Audit",
        original_filename="zero_day.txt",
        mime_type="text/plain",
        file_size=256,
        content_hash="hash-phx-sec",
        raw_text="CVE-2026-9999 auth bypass requires emergency patch before release.",
        cleaned_text="CVE-2026-9999 auth bypass requires emergency patch before release.",
    )
    pol_restricted = DocumentAccessPolicy(
        id="pol-phx-sec",
        document_id=doc_restricted.id,
        classification="RESTRICTED",
        allowed_roles=["ADMIN", "EXECUTIVE"],
        allowed_departments=["Security"],
        allowed_users=[],
        allowed_projects=[],
    )
    db_session.add_all([prj, doc_review, doc_restricted, pol_restricted])

    # Knowledge Records
    rec_prj = KnowledgeRecord(
        id="rec-phx-prj",
        record_type="PROJECT",
        canonical_identifier="PRJ-PHX",
        title="Project Phoenix",
        description="Core customer portal release.",
        project_id=prj.id,
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc_review.id,
    )
    rec_approved_tue = KnowledgeRecord(
        id="rec-phx-dec-tue",
        record_type="DECISION",
        canonical_identifier="DEC-PHX-TUE",
        title="Approve Tuesday Release for Project Phoenix",
        description="Approved Tuesday release to avoid Friday DB migration freeze and weekend on-call risk.",
        project_id=prj.id,
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc_review.id,
        effective_from=t2,
    )
    rec_unapproved_wed = KnowledgeRecord(
        id="rec-phx-prop-wed",
        record_type="DECISION",
        canonical_identifier="PROP-PHX-WED",
        title="Suggestion: Move Phoenix Release to Wednesday",
        description="Unapproved suggestion to delay release to Wednesday for extra QA.",
        project_id=prj.id,
        classification="INTERNAL",
        lifecycle_status="PROPOSED",
        validation_status="UNVERIFIED",
        source_document_id=doc_review.id,
        effective_from=t3,
    )
    rec_restricted = KnowledgeRecord(
        id="rec-phx-sec-node",
        record_type="CLAIM",
        canonical_identifier="CLM-PHX-CVE",
        title="Restricted Zero-Day CVE-2026-9999 Blocking Finding",
        description="Sensitive vulnerability details: CVE-2026-9999 auth bypass.",
        project_id=prj.id,
        classification="RESTRICTED",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc_restricted.id,
    )
    db_session.add_all([rec_prj, rec_approved_tue, rec_unapproved_wed, rec_restricted])
    db_session.flush()

    kd_tue = KnowledgeDecision(
        id="kd-phx-tue",
        knowledge_record_id=rec_approved_tue.id,
        canonical_decision_id="DEC-PHX-TUE",
        decision_action="APPROVE_RELEASE",
        stated_status="APPROVED",
        authority_status="AUTHORIZED_APPROVER",
        approver_canonical_id="emp-vp-eng",
    )
    kd_wed = KnowledgeDecision(
        id="kd-phx-wed",
        knowledge_record_id=rec_unapproved_wed.id,
        canonical_decision_id="PROP-PHX-WED",
        decision_action="PROPOSE_RELEASE",
        stated_status="PROPOSED",
        authority_status="APPROVER_AUTHORITY_UNVERIFIED",
    )
    ev_tue = KnowledgeEvidenceLink(
        id="ev-phx-tue",
        knowledge_record_id=rec_approved_tue.id,
        evidence_id="ev-rev-01",
        source_document_id=doc_review.id,
        quoted_text="Review board approved Tuesday release to avoid Friday DB migration freeze.",
        exact_match=True,
    )
    rel_tue = KnowledgeRelationship(
        id="rel-tue-affects-phx",
        source_record_id=rec_approved_tue.id,
        source_node_type="DECISION",
        target_record_id=rec_prj.id,
        target_node_type="PROJECT",
        relationship_type="AFFECTS",
        verification_status="VERIFIED",
        classification="INTERNAL",
        exact_quote="Review board approved Tuesday release to avoid Friday DB migration freeze.",
        source_document_id=doc_review.id,
    )
    rel_sec = KnowledgeRelationship(
        id="rel-sec-affects-phx",
        source_record_id=rec_restricted.id,
        source_node_type="CLAIM",
        target_record_id=rec_prj.id,
        target_node_type="PROJECT",
        relationship_type="AFFECTS",
        verification_status="VERIFIED",
        classification="RESTRICTED",
        exact_quote="CVE-2026-9999 auth bypass requires emergency patch.",
        source_document_id=doc_restricted.id,
    )
    db_session.add_all([kd_tue, kd_wed, ev_tue, rel_tue, rel_sec])

    # Bitemporal facts: Friday proposed (T1..T2), Tuesday approved (T2..), Restricted CVE (T2..)
    tf_fri = TemporalFact(
        id="tf-phx-fri",
        stable_fact_id="fact-phx-release",
        subject_entity_id=prj.id,
        subject_type="PROJECT",
        predicate="release_date",
        object_value="Friday (Proposed)",
        valid_from=t1,
        valid_to=t2,
        recorded_at=t1,
        status="HISTORICALLY_SUPERSEDED",
        change_type="INITIAL",
        change_reason="Initial Friday release proposal.",
        source_document_id=doc_review.id,
        source_evidence_id="ev-prop-01",
        validation_status="SUPPORTED",
        classification="INTERNAL",
    )
    tf_tue = TemporalFact(
        id="tf-phx-tue",
        stable_fact_id="fact-phx-release",
        subject_entity_id=prj.id,
        subject_type="PROJECT",
        predicate="release_date",
        object_value="Tuesday (Approved)",
        valid_from=t2,
        valid_to=None,
        recorded_at=t2,
        status="TEMPORALLY_VALID",
        change_type="CORRECTION",
        change_reason="Review changed release to Tuesday to avoid Friday DB migration freeze.",
        source_document_id=doc_review.id,
        source_evidence_id="ev-rev-01",
        validation_status="SUPPORTED",
        classification="INTERNAL",
    )
    tf_sec = TemporalFact(
        id="tf-phx-sec",
        stable_fact_id="fact-phx-cve",
        subject_entity_id=prj.id,
        subject_type="PROJECT",
        predicate="security_blocker",
        object_value="CVE-2026-9999",
        valid_from=t2,
        recorded_at=t2,
        status="TEMPORALLY_VALID",
        source_document_id=doc_restricted.id,
        source_evidence_id="ev-sec-99",
        validation_status="SUPPORTED",
        classification="RESTRICTED",
    )
    db_session.add_all([tf_fri, tf_tue, tf_sec])
    db_session.commit()

    return {
        "cleared_headers": {"Authorization": f"Bearer {auth.create_access_token(cleared_user)}"},
        "emp_headers": {"Authorization": f"Bearer {auth.create_access_token(unprivileged_user)}"},
        "project": prj,
        "t1": t1,
        "t2": t2,
        "t3": t3,
    }


def test_judging_story_end_to_end(client, db_session, judging_scenario):
    s = judging_scenario
    cleared = s["cleared_headers"]
    emp = s["emp_headers"]

    # --- AUTHORIZED EMPLOYEE FLOW ---
    # 1. Current approved release date -> Tuesday
    cur_hist = client.post(
        "/api/v1/history/ask",
        json={"query_text": "What is the approved release date for Project Phoenix on 2025-10-10?"},
        headers=emp,
    )
    assert cur_hist.status_code == 200
    assert "Tuesday" in cur_hist.json()["answer_text"]
    assert len(cur_hist.json()["citations"]) >= 1

    # 2. Why it changed -> documented rationale + exact evidence
    srch_tue = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Tuesday release DB migration freeze"},
        headers=emp,
    )
    assert srch_tue.status_code == 200
    assert any("Tuesday" in r["title"] for r in srch_tue.json()["results"])
    assert any("DB migration freeze" in (r.get("snippet") or "") for r in srch_tue.json()["results"])

    # 3. Prior plan -> Friday with historical context
    prior_hist = client.post(
        "/api/v1/history/ask",
        json={"query_text": "What was the planned release date for Project Phoenix on 2025-10-02?"},
        headers=emp,
    )
    assert prior_hist.status_code == 200
    assert "Friday" in prior_hist.json()["answer_text"]

    # 4. Conflicting suggestion (Wednesday) shown as unapproved (PROPOSED / UNVERIFIED)
    srch_wed = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Wednesday"},
        headers=emp,
    )
    assert srch_wed.status_code == 200
    wed_results = [r for r in srch_wed.json()["results"] if "Wednesday" in r["title"]]
    assert len(wed_results) >= 1
    assert wed_results[0]["validation_status"] == "UNVERIFIED"
    assert wed_results[0]["authority_status"] == "APPROVER_AUTHORITY_UNVERIFIED"

    # --- USER WITHOUT ACCESS TO RESTRICTED SOURCE ---
    # Must NOT see CVE-2026-9999 in search, graph, history, overview, or chat
    sec_search = client.post(
        "/api/v1/intelligence/search",
        json={"query": "CVE-2026-9999"},
        headers=emp,
    )
    assert sec_search.status_code == 200
    assert sec_search.json()["results"] == []

    sec_graph = client.get("/api/v1/graph/explore?node_id=rec-phx-prj&depth=2", headers=emp)
    assert sec_graph.status_code == 200
    assert "CVE-2026-9999" not in str(sec_graph.json())

    sec_hist = client.post(
        "/api/v1/history/ask",
        json={"query_text": "What was the security blocker for Project Phoenix on 2025-10-10?"},
        headers=emp,
    )
    assert sec_hist.status_code == 200
    assert "CVE-2026-9999" not in sec_hist.json()["answer_text"]

    # Cleared executive CAN see the restricted security blocker
    cleared_hist = client.post(
        "/api/v1/history/ask",
        json={"query_text": "What was the security blocker for Project Phoenix on 2025-10-10?"},
        headers=cleared,
    )
    assert cleared_hist.status_code == 200
    assert "CVE-2026-9999" in cleared_hist.json()["answer_text"]


def test_unseen_query_benchmark_rubric(client, db_session, judging_scenario):
    """
    Runs a small unseen-query benchmark across the 5 rubric dimensions:
    1. Answer correctness
    2. Evidence / rationale
    3. Conflict / time handling
    4. Authorization / uncertainty
    5. Usable citations
    """
    s = judging_scenario
    emp = s["emp_headers"]

    benchmark_cases = [
        {
            "name": "Q1_current_authoritative_state",
            "endpoint": "/api/v1/history/ask",
            "payload": {"query_text": "What is the release date for Project Phoenix on 2025-10-09?"},
            "check": lambda d: "Tuesday" in d["answer_text"] and len(d["citations"]) > 0,
        },
        {
            "name": "Q2_prior_historical_state",
            "endpoint": "/api/v1/history/ask",
            "payload": {"query_text": "What was the release date for Project Phoenix on 2025-10-03?"},
            "check": lambda d: "Friday" in d["answer_text"] and d["interpretation_mode"] == "VALID_TIME",
        },
        {
            "name": "Q3_unknown_project_abstention",
            "endpoint": "/api/v1/history/ask",
            "payload": {"query_text": "What is the release date for Project Nebula on 2025-10-09?"},
            "check": lambda d: d["uncertainty_status"] == "UNRESOLVED_SUBJECT" and d["clarification_needed"] is True,
        },
        {
            "name": "Q4_restricted_non_disclosure",
            "endpoint": "/api/v1/history/ask",
            "payload": {"query_text": "What is the CVE-2026-9999 status for Project Phoenix on 2025-10-09?"},
            "check": lambda d: "CVE-2026-9999" not in d["answer_text"],
        },
        {
            "name": "Q5_unapproved_proposal_distinction",
            "endpoint": "/api/v1/intelligence/search",
            "payload": {"query": "Wednesday release"},
            "check": lambda d: any(r["validation_status"] == "UNVERIFIED" and "Wednesday" in r["title"] for r in d["results"]),
        },
    ]

    passed = 0
    for case in benchmark_cases:
        resp = client.post(case["endpoint"], json=case["payload"], headers=emp)
        assert resp.status_code == 200
        if case["check"](resp.json()):
            passed += 1

    assert passed == len(benchmark_cases)
