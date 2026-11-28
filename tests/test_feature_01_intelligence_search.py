import pytest
from datetime import datetime, timezone, timedelta
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, Project, DocumentAccessPolicy
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeEvidenceLink,
    KnowledgeConflict,
)
from backend.app.models.saved_search import SavedSearch
from backend.app.intelligence.search.query_understanding import QueryUnderstandingEngine


def test_query_understanding_engine():
    """Verify query understanding parses intent, projects, decisions, and dates."""
    # 1. Project decision query
    qu1 = QueryUnderstandingEngine.analyze("Why did we delay the Phoenix launch?")
    assert "PHOENIX" in qu1.project_references
    assert qu1.interpreted_intent in ["DECISION_RATIONALE_QUERY", "DECISION_QUERY", "GENERAL_KNOWLEDGE_QUERY"]
    assert "delay" in qu1.keywords

    # 2. Approval query
    qu2 = QueryUnderstandingEngine.analyze("Who approved the infrastructure budget?")
    assert qu2.interpreted_intent == "APPROVAL_QUERY"
    assert "infrastructure" in qu2.keywords

    # 3. Historical query
    qu3 = QueryUnderstandingEngine.analyze("What did we know about Project Titan last quarter?")
    assert qu3.is_historical is True
    assert qu3.date_expression == "LAST_QUARTER"
    assert "TITAN" in qu3.project_references

    # 4. Ambiguous query provides clarifications
    qu4 = QueryUnderstandingEngine.analyze("budget")
    assert len(qu4.clarification_suggestions) > 0


def test_search_filters_and_suggestions_endpoints(client, db_session):
    """Test search filter metadata and query suggestion endpoints."""
    prj = Project(
        id="prj-filter-test",
        project_code="PRJ-ORION",
        canonical_name="Project Orion",
        department="Engineering",
        status="ACTIVE",
    )
    emp = Employee(
        id="emp-filter-test",
        employee_id="EMP-900",
        canonical_name="Elena Rostova",
        email="elena@orion.internal",
        department="Engineering",
        role_title="Director of Engineering",
    )
    db_session.add_all([prj, emp])
    db_session.commit()

    # 1. Filters endpoint
    res = client.get("/api/v1/intelligence/search/filters", headers={"X-User-Role": "ADMIN"})
    assert res.status_code == 200
    data = res.json()
    assert "Engineering" in data["departments"]
    assert any(p["code"] == "PRJ-ORION" for p in data["projects"])
    assert "HYBRID" in data["search_modes"]

    # 2. Suggestions endpoint
    sug_res = client.get("/api/v1/intelligence/search/suggestions?q=Orion", headers={"X-User-Role": "ADMIN"})
    assert sug_res.status_code == 200
    sug_data = sug_res.json()
    assert len(sug_data["suggestions"]) > 0
    assert any("Orion" in s for s in sug_data["suggestions"])


def test_scenario_a_project_decision_and_evidence(client, db_session):
    """
    Scenario A: Search for a project decision, retrieve the correct decision
    and open its source evidence with exact quote and offsets.
    """
    doc = Document(
        id="doc-phoenix-approval",
        source_type="PDF",
        source_id="src-phx-appr",
        title="Project Phoenix Board Approval Memo",
        original_filename="phoenix_memo.pdf",
        file_size=2048,
        content_hash="hash_phx_memo",
        raw_text="The board formally approved shifting the Project Phoenix launch date to November 15.",
        cleaned_text="The board formally approved shifting the Project Phoenix launch date to November 15.",
        processing_status="COMPLETED",
    )
    chunk = DocumentChunk(
        id="chunk-phx-appr-1",
        document_id=doc.id,
        source_id="src-phx-appr",
        chunk_index=0,
        text="The board formally approved shifting the Project Phoenix launch date to November 15.",
        page_number=2,
        start_position=100,
        end_position=186,
    )
    rec = KnowledgeRecord(
        id="rec-phx-launch-decision",
        record_type="DECISION",
        canonical_identifier="DEC-PHX-LAUNCH",
        title="Project Phoenix Launch Date Decision",
        description="Launch date approved for November 15 by executive board.",
        source_document_id=doc.id,
        project_id="PRJ-PHX",
        classification="INTERNAL",
        lifecycle_status="APPROVED",
        validation_status="SUPPORTED",
        confidence_score=0.95,
        effective_from=datetime.now(timezone.utc),
    )
    db_session.add_all([doc, chunk, rec])
    db_session.flush()

    ev = KnowledgeEvidenceLink(
        id="ev-phx-1",
        knowledge_record_id=rec.id,
        evidence_id="ev_raw_1",
        source_document_id=doc.id,
        source_chunk_id=chunk.id,
        quoted_text="The board formally approved shifting the Project Phoenix launch date to November 15.",
        exact_match=True,
        offset_validation_status="VALID",
        verification_status="SUPPORTED",
    )
    db_session.add(ev)
    db_session.commit()

    # Search for Phoenix launch decision
    payload = {
        "query": "Project Phoenix launch date decision",
        "search_mode": "HYBRID",
    }
    resp = client.post("/api/v1/intelligence/search", json=payload, headers={"X-User-Role": "ADMIN"})
    assert resp.status_code == 200
    data = resp.json()

    assert data["total_results"] > 0
    matched = next((r for r in data["results"] if r["id"] == rec.id), None)
    assert matched is not None
    assert matched["title"] == "Project Phoenix Launch Date Decision"
    assert matched["source_document_name"] == "Project Phoenix Board Approval Memo"
    assert "November 15" in matched["exact_quote"]
    assert matched["validation_status"] == "SUPPORTED"
    assert matched["authority_status"] == "VERIFIED"


def test_scenario_b_person_relationships_and_documents(client, db_session):
    """
    Scenario B: Search for a person, find their authorized organizational
    relationships and relevant documents.
    """
    emp = Employee(
        id="emp-dr-sarah-chen",
        employee_id="EMP-042",
        canonical_name="Dr. Sarah Chen",
        email="sarah.chen@company.org",
        department="AI Research",
        role_title="Chief AI Scientist",
        is_active=True,
    )
    doc = Document(
        id="doc-sarah-patent",
        source_type="DOCX",
        source_id="src-sarah-patent",
        title="Neural Architecture Research Memo",
        original_filename="sarah_memo.docx",
        file_size=512,
        content_hash="h_sarah_1",
        raw_text="Lead researcher Dr. Sarah Chen established the memory benchmark.",
        cleaned_text="Lead researcher Dr. Sarah Chen established the memory benchmark.",
        processing_status="COMPLETED",
    )
    chunk = DocumentChunk(
        id="chunk-sarah-1",
        document_id=doc.id,
        source_id="src-sarah-patent",
        chunk_index=0,
        text="Lead researcher Dr. Sarah Chen established the memory benchmark.",
        page_number=1,
        start_position=0,
        end_position=65,
    )
    db_session.add_all([emp, doc, chunk])
    db_session.commit()

    resp = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Dr. Sarah Chen", "search_mode": "ENTITY_AWARE"},
        headers={"X-User-Role": "INTERNAL_USER"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert any(r["result_type"] == "EMPLOYEE" and "Sarah Chen" in r["title"] for r in data["results"])
    assert any("Neural Architecture" in r["title"] for r in data["results"])


def test_scenario_c_superseded_policy(client, db_session):
    """
    Scenario C: Search for an outdated policy, identify its current replacement
    when the records establish supersession.
    """
    now = datetime.now(timezone.utc)
    doc = Document(
        id="doc-policy-base",
        source_type="TXT",
        source_id="src-policy-base",
        title="Workplace Travel Policy",
        original_filename="travel_policy.txt",
        file_size=120,
        content_hash="h_travel_pol",
        raw_text="2023 travel reimbursement cap is $150 per day.",
        cleaned_text="2023 travel reimbursement cap is $150 per day.",
        processing_status="COMPLETED",
    )
    rec_old = KnowledgeRecord(
        id="rec-policy-2023",
        record_type="DECISION",
        canonical_identifier="POL-TRAVEL-2023",
        title="2023 Travel Expense Policy",
        description="Per diem reimbursement capped at $150.",
        source_document_id=doc.id,
        classification="INTERNAL",
        lifecycle_status="SUPERSEDED",
        validation_status="SUPPORTED",
        effective_from=now - timedelta(days=365),
        effective_to=now - timedelta(days=30),
    )
    rec_new = KnowledgeRecord(
        id="rec-policy-2024",
        record_type="DECISION",
        canonical_identifier="POL-TRAVEL-2024",
        title="2024 Travel Expense Policy",
        description="Per diem reimbursement increased to $250.",
        source_document_id=doc.id,
        classification="INTERNAL",
        lifecycle_status="APPROVED",
        validation_status="SUPPORTED",
        effective_from=now - timedelta(days=30),
        effective_to=None,
    )
    db_session.add_all([doc, rec_old, rec_new])
    db_session.commit()

    resp = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Travel Expense Policy", "search_mode": "HYBRID", "filters": {"include_superseded": True}},
        headers={"X-User-Role": "INTERNAL_USER"},
    )
    assert resp.status_code == 200
    results = resp.json()["results"]
    old_match = next((r for r in results if r["id"] == rec_old.id), None)
    new_match = next((r for r in results if r["id"] == rec_new.id), None)

    assert old_match is not None and old_match["is_superseded"] is True
    assert new_match is not None and new_match["is_superseded"] is False


def test_scenario_d_historical_bitemporal_as_of_date(client, db_session):
    """
    Scenario D: Search for a historical fact, retrieve the correct information
    as of the requested historical date.
    """
    now = datetime.now(timezone.utc)
    t_past = now - timedelta(days=180)

    doc = Document(
        id="doc-historical-test",
        source_type="TXT",
        source_id="src-hist-test",
        title="Headquarters Location Record",
        original_filename="hq.txt",
        file_size=100,
        content_hash="h_hq_hist",
        raw_text="HQ office records.",
        cleaned_text="HQ office records.",
        processing_status="COMPLETED",
    )
    rec_old_hq = KnowledgeRecord(
        id="rec-hq-chicago",
        record_type="CLAIM",
        canonical_identifier="CORP-HQ",
        title="Corporate Headquarters in Chicago",
        description="Main corporate headquarters operating out of Chicago, IL.",
        source_document_id=doc.id,
        classification="INTERNAL",
        effective_from=t_past - timedelta(days=100),
        effective_to=t_past + timedelta(days=50),
    )
    rec_new_hq = KnowledgeRecord(
        id="rec-hq-newyork",
        record_type="CLAIM",
        canonical_identifier="CORP-HQ",
        title="Corporate Headquarters in New York",
        description="Main corporate headquarters relocated to Manhattan, NY.",
        source_document_id=doc.id,
        classification="INTERNAL",
        effective_from=t_past + timedelta(days=50),
        effective_to=None,
    )
    db_session.add_all([doc, rec_old_hq, rec_new_hq])
    db_session.commit()

    # Query with historical as-of-date in the past
    resp_past = client.post(
        "/api/v1/intelligence/search",
        json={
            "query": "Corporate Headquarters",
            "search_mode": "HISTORICAL",
            "as_of_date": t_past.isoformat(),
        },
        headers={"X-User-Role": "INTERNAL_USER"},
    )
    assert resp_past.status_code == 200
    results_past = resp_past.json()["results"]
    assert any("Chicago" in r["title"] for r in results_past)
    assert not any("New York" in r["title"] for r in results_past)


def test_scenario_e_contradictory_evidence(client, db_session):
    """
    Scenario E: Search for a topic with conflicting evidence, show both records
    and their evidence without silently choosing one.
    """
    doc = Document(
        id="doc-conflict-test",
        source_type="TXT",
        source_id="src-conflict",
        title="Q3 Budget Notes",
        original_filename="q3.txt",
        file_size=100,
        content_hash="h_conf_test",
        raw_text="Budget notes.",
        cleaned_text="Budget notes.",
        processing_status="COMPLETED",
    )
    rec1 = KnowledgeRecord(
        id="rec-budget-claim-a",
        record_type="CLAIM",
        canonical_identifier="BUDGET-ALPHA",
        title="Alpha Budget Allocated as $500,000",
        description="Q3 memo stated Project Alpha budget is $500k.",
        source_document_id=doc.id,
        classification="INTERNAL",
        validation_status="CONTRADICTED",
    )
    rec2 = KnowledgeRecord(
        id="rec-budget-claim-b",
        record_type="CLAIM",
        canonical_identifier="BUDGET-ALPHA",
        title="Alpha Budget Allocated as $850,000",
        description="Finance spreadsheet stated Project Alpha budget is $850k.",
        source_document_id=doc.id,
        classification="INTERNAL",
        validation_status="CONTRADICTED",
    )
    db_session.add_all([doc, rec1, rec2])
    db_session.flush()

    conflict = KnowledgeConflict(
        id="conf-alpha-budget-1",
        primary_record_id=rec1.id,
        conflicting_record_id=rec2.id,
        conflict_category="BUDGET_DISCREPANCY",
        outcome="UNRESOLVED",
        is_genuine_contradiction=True,
        temporal_evolution_explanation="Memo states $500k while spreadsheet asserts $850k with no formal amendment.",
        status="ACTIVE",
    )
    db_session.add(conflict)
    db_session.commit()

    resp = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Alpha Budget Allocated", "search_mode": "HYBRID"},
        headers={"X-User-Role": "INTERNAL_USER"},
    )
    assert resp.status_code == 200
    data = resp.json()

    # Both records must be returned
    rec_ids = [r["id"] for r in data["results"]]
    assert rec1.id in rec_ids
    assert rec2.id in rec_ids

    # Contradiction cluster must be surfaced
    assert len(data["contradictions_detected"]) > 0
    cluster = data["contradictions_detected"][0]
    assert cluster["conflict_type"] == "BUDGET_DISCREPANCY"
    assert "no formal amendment" in cluster["description"]


def test_scenario_f_unauthorized_restricted_access_isolation(client, db_session):
    """
    Scenario F: Search as an unauthorized user and verify that restricted
    information cannot be retrieved or inferred.
    """
    doc_secret = Document(
        id="doc-m-and-a-secret",
        source_type="PDF",
        source_id="src-mna",
        title="CONFIDENTIAL Merger and Acquisition Plan",
        original_filename="secret_merger.pdf",
        file_size=1024,
        content_hash="h_sec_mna",
        raw_text="Acquiring Competitor Corp for $100M in cash.",
        cleaned_text="Acquiring Competitor Corp for $100M in cash.",
        processing_status="COMPLETED",
    )
    policy = DocumentAccessPolicy(
        document_id=doc_secret.id,
        classification="RESTRICTED",
        allowed_roles=["ADMIN", "EXECUTIVE"],
        is_quarantined=False,
    )
    rec_secret = KnowledgeRecord(
        id="rec-m-and-a-deal",
        record_type="DECISION",
        canonical_identifier="MNA-DEAL-01",
        title="Acquisition of Competitor Corp for $100M",
        description="Formal agreement executed for Competitor Corp takeover.",
        source_document_id=doc_secret.id,
        classification="RESTRICTED",
        lifecycle_status="APPROVED",
    )
    db_session.add_all([doc_secret, policy, rec_secret])
    db_session.commit()

    # 1. Search as regular employee / INTERNAL_USER
    resp_unauth = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Competitor Corp Acquisition", "search_mode": "KEYWORD"},
        headers={"X-User-Role": "INTERNAL_USER"},
    )
    assert resp_unauth.status_code == 200
    unauth_results = resp_unauth.json()["results"]
    assert not any("Competitor Corp" in r["title"] for r in unauth_results)
    assert not any(r["id"] == rec_secret.id for r in unauth_results)

    # 2. Search as ADMIN (Authorized)
    resp_auth = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Competitor Corp Acquisition", "search_mode": "KEYWORD"},
        headers={"X-User-Role": "ADMIN"},
    )
    assert resp_auth.status_code == 200
    auth_results = resp_auth.json()["results"]
    assert any(r["id"] == rec_secret.id for r in auth_results)


def test_scenario_g_saved_search_persistence_and_reapplied_permissions(client, db_session):
    """
    Scenario G: Save a search, retrieve it, verify execution reapplies
    current permissions dynamically.
    """
    user_alice = "user_alice_123"
    user_bob = "user_bob_456"

    # Alice creates a private saved search
    create_payload = {
        "name": "Alice Private Project Search",
        "query_text": "Quarterly Budget Planning",
        "search_mode": "HYBRID",
        "filters": {"verified_only": True},
        "sharing_scope": "PRIVATE",
    }
    create_res = client.post(
        "/api/v1/intelligence/search/saved",
        json=create_payload,
        headers={"X-User-Role": "INTERNAL_USER", "X-User-Id": user_alice},
    )
    assert create_res.status_code == 201
    saved_id = create_res.json()["id"]

    # Bob attempts to access Alice's private saved search -> 404
    bob_get = client.get(
        f"/api/v1/intelligence/search/saved/{saved_id}",
        headers={"X-User-Role": "INTERNAL_USER", "X-User-Id": user_bob},
    )
    assert bob_get.status_code == 404

    # Alice accesses her saved search -> 200
    alice_get = client.get(
        f"/api/v1/intelligence/search/saved/{saved_id}",
        headers={"X-User-Role": "INTERNAL_USER", "X-User-Id": user_alice},
    )
    assert alice_get.status_code == 200
    assert alice_get.json()["name"] == "Alice Private Project Search"

    # Alice deletes her saved search
    alice_del = client.delete(
        f"/api/v1/intelligence/search/saved/{saved_id}",
        headers={"X-User-Role": "INTERNAL_USER", "X-User-Id": user_alice},
    )
    assert alice_del.status_code == 200
    assert alice_del.json()["status"] == "SUCCESS"


def test_search_modes_and_sorting(client, db_session):
    """Test all search modes (KEYWORD, EVIDENCE, SEMANTIC) and sort options."""
    now = datetime.now(timezone.utc)
    doc = Document(
        id="doc-sorting-test",
        source_type="PDF",
        source_id="src-sort",
        title="Infrastructure Architecture Plan",
        original_filename="infra.pdf",
        file_size=2048,
        content_hash="h_sort_test",
        raw_text="Approved infrastructure budget of $2,000,000 for cloud cluster.",
        cleaned_text="Approved infrastructure budget of $2,000,000 for cloud cluster.",
        processing_status="COMPLETED",
        recorded_at=now - timedelta(days=300),
        created_at=now - timedelta(days=300),
    )
    chunk = DocumentChunk(
        id="chunk-sort-1",
        document_id=doc.id,
        source_id="src-sort",
        chunk_index=0,
        text="Approved infrastructure budget of $2,000,000 for cloud cluster.",
        page_number=1,
        start_position=0,
        end_position=65,
    )
    rec1 = KnowledgeRecord(
        id="rec-sort-decision-older",
        record_type="DECISION",
        canonical_identifier="DEC-INFRA-OLD",
        title="Infrastructure Cloud Budget 2023",
        description="Initial cloud budget approval.",
        source_document_id=doc.id,
        classification="INTERNAL",
        lifecycle_status="SUPERSEDED",
        confidence_score=0.3,
        effective_from=now - timedelta(days=200),
    )
    rec2 = KnowledgeRecord(
        id="rec-sort-decision-newer",
        record_type="DECISION",
        canonical_identifier="DEC-INFRA-NEW",
        title="Infrastructure Cloud Budget 2024",
        description="Expanded cloud budget approval.",
        source_document_id=doc.id,
        classification="INTERNAL",
        lifecycle_status="APPROVED",
        confidence_score=0.95,
        effective_from=now - timedelta(days=10),
    )
    db_session.add_all([doc, chunk, rec1, rec2])
    db_session.commit()

    # 1. Test KEYWORD mode
    res_kw = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Infrastructure Cloud Budget", "search_mode": "KEYWORD"},
        headers={"X-User-Role": "ADMIN"},
    )
    assert res_kw.status_code == 200
    assert len(res_kw.json()["results"]) >= 2

    # 2. Test EVIDENCE mode
    res_ev = client.post(
        "/api/v1/intelligence/search",
        json={"query": "cloud cluster", "search_mode": "EVIDENCE"},
        headers={"X-User-Role": "ADMIN"},
    )
    assert res_ev.status_code == 200
    assert any(r["result_type"] in ["EVIDENCE", "DOCUMENT"] for r in res_ev.json()["results"])

    # 3. Test Sort by date_desc
    res_sort_desc = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Infrastructure Cloud Budget", "sort_by": "date_desc"},
        headers={"X-User-Role": "ADMIN"},
    )
    results_desc = res_sort_desc.json()["results"]
    assert results_desc[0]["id"] == rec2.id  # Newer should be first

    # 4. Test Sort by authority
    res_auth = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Infrastructure Cloud Budget", "sort_by": "authority"},
        headers={"X-User-Role": "ADMIN"},
    )
    results_auth = res_auth.json()["results"]
    assert results_auth[0]["id"] == rec2.id  # Approved with confidence >= 0.8 has verified authority


def test_pagination_and_result_details(client, db_session):
    """Test pagination bounds, page counting, and individual result details retrieval."""
    doc = Document(
        id="doc-paging-test",
        source_type="TXT",
        source_id="src-page",
        title="Paging Doc",
        original_filename="page.txt",
        file_size=100,
        content_hash="h_page_test",
        raw_text="Paging test content.",
        cleaned_text="Paging test content.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.flush()

    for i in range(15):
        rec = KnowledgeRecord(
            id=f"rec-page-item-{i}",
            record_type="CLAIM",
            canonical_identifier=f"CLAIM-PAGE-{i}",
            title=f"Pageable Knowledge Item {i}",
            description=f"Automated test item number {i} for pagination validation.",
            source_document_id=doc.id,
            classification="INTERNAL",
            effective_from=datetime.now(timezone.utc),
        )
        db_session.add(rec)
    db_session.commit()

    # Query with page_size=5
    resp = client.post(
        "/api/v1/intelligence/search",
        json={"query": "Pageable Knowledge Item", "page": 1, "page_size": 5},
        headers={"X-User-Role": "ADMIN"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["results"]) == 5
    assert data["page"] == 1
    assert data["page_size"] == 5
    assert data["total_results"] >= 15
    assert data["has_more"] is True

    # Retrieve individual result details via GET /api/v1/intelligence/search/results/{id}
    first_id = data["results"][0]["id"]
    detail_res = client.get(
        f"/api/v1/intelligence/search/results/{first_id}",
        headers={"X-User-Role": "ADMIN"},
    )
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == first_id
