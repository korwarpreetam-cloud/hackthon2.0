import io
import zipfile
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from unittest.mock import patch
import httpx

from backend.app.main import app
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.models.security import UserAccount
from backend.app.models.document import Document
from backend.app.models.context import Project, DocumentAccessPolicy
from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeRelationship
from backend.app.models.temporal import TemporalFact
from backend.app.models.normalization import CanonicalDecision
from backend.app.security.auth_service import AuthenticationService
from backend.app.intelligence.temporal.historical_intelligence_service import HistoricalIntelligenceService
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService
from backend.app.ai.llm_provider import get_llm_provider, MockLLMProvider, ProductionLLMProvider
from backend.app.ai.schemas import LLMRequest
from backend.app.extraction.exceptions import LLMProviderError, LLMTimeoutError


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
def security_users(db_session: Session):
    auth = AuthenticationService(db_session)
    from backend.app.security.auth_service import hash_password

    admin = UserAccount(
        id="usr-sec-admin",
        username="sec_admin",
        email="sec_admin@acme.corp",
        password_hash=hash_password("Pass123!"),
        full_name="Security Admin",
        role="ADMIN",
        organization_id="org-acme-corp",
        department="Security",
        is_active=True,
    )
    emp_acme = UserAccount(
        id="usr-sec-emp",
        username="sec_emp",
        email="sec_emp@acme.corp",
        password_hash=hash_password("Pass123!"),
        full_name="Acme Employee",
        role="EMPLOYEE",
        organization_id="org-acme-corp",
        department="Engineering",
        is_active=True,
    )
    emp_other_org = UserAccount(
        id="usr-sec-other",
        username="other_org_user",
        email="user@other.corp",
        password_hash=hash_password("Pass123!"),
        full_name="Other Org User",
        role="ADMIN",
        organization_id="org-foreign",
        department="Executive",
        is_active=True,
    )
    revoked_user = UserAccount(
        id="usr-sec-revoked",
        username="revoked_emp",
        email="revoked@acme.corp",
        password_hash=hash_password("Pass123!"),
        full_name="Revoked User",
        role="EMPLOYEE",
        organization_id="org-acme-corp",
        department="Engineering",
        is_active=False,
    )
    db_session.add_all([admin, emp_acme, emp_other_org, revoked_user])
    db_session.commit()

    return {
        "admin": admin,
        "admin_token": auth.create_access_token(admin),
        "emp": emp_acme,
        "emp_token": auth.create_access_token(emp_acme),
        "other_org": emp_other_org,
        "other_token": auth.create_access_token(emp_other_org),
        "revoked": revoked_user,
        "revoked_token": auth.create_access_token(revoked_user),
    }


# ==============================================================================
# STEP 2: AUTHORIZATION ADVERSARIAL TESTS
# ==============================================================================

def test_arbitrary_api_key_rejected(client):
    res = client.get("/api/v1/product/overview", headers={"X-API-Key": "anything-arbitrary"})
    assert res.status_code == 401


def test_trusted_api_key_accepted_ignores_spoofed_role(client, monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_API_KEYS", "trusted-secret-key-999")
    res = client.get(
        "/api/v1/product/overview",
        headers={"X-API-Key": "trusted-secret-key-999", "X-User-Role": "ADMIN"},
    )
    assert res.status_code == 200


def test_spoofed_role_header_rejected_when_demo_disabled_and_in_prod(client, monkeypatch):
    monkeypatch.setattr(settings, "LOCAL_DEMO_MODE", False)
    res = client.get("/api/v1/product/overview", headers={"X-User-Role": "ADMIN"})
    assert res.status_code == 401

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "prod-secret-key-at-least-16-chars")
    monkeypatch.setattr(settings, "LOCAL_DEMO_MODE", True)  # Even if set, prod ignores demo mode!
    res_prod = client.get("/api/v1/product/overview", headers={"X-User-Role": "ADMIN"})
    assert res_prod.status_code == 401


def test_production_fails_closed_without_jwt_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "")
    res = client.get("/api/v1/product/overview")
    assert res.status_code == 500


def test_revoked_user_token_rejected(client, security_users):
    res = client.get(
        "/api/v1/product/overview",
        headers={"Authorization": f"Bearer {security_users['revoked_token']}"},
    )
    assert res.status_code == 401


def test_restricted_content_never_leaks_across_surfaces(client, db_session, security_users):
    doc = Document(
        id="doc-secret-ma",
        source_id="SEC-MA-01",
        source_type="MANUAL_UPLOAD",
        title="Project Nightfall Acquisition Secret",
        original_filename="nightfall.txt",
        mime_type="text/plain",
        file_size=128,
        content_hash="hash-nightfall-01",
        raw_text="Confidential acquisition price is 900M.",
        cleaned_text="Confidential acquisition price is 900M.",
    )
    rec_secret = KnowledgeRecord(
        id="rec-nightfall-secret",
        record_type="DECISION",
        canonical_identifier="DEC-NIGHTFALL",
        title="Approve Project Nightfall Acquisition",
        description="Secret M&A board approval for 900M.",
        classification="RESTRICTED",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    rec_public = KnowledgeRecord(
        id="rec-public-alpha",
        record_type="PROJECT",
        canonical_identifier="PRJ-PUBLIC",
        title="Public Office Move",
        description="Relocating office desks.",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    rel_secret = KnowledgeRelationship(
        id="rel-nightfall-link",
        source_record_id=rec_public.id,
        source_node_type="PROJECT",
        target_record_id=rec_secret.id,
        target_node_type="DECISION",
        relationship_type="AFFECTS",
        classification="RESTRICTED",
        exact_quote="Nightfall secret quote",
    )
    fact_secret = TemporalFact(
        id="tf-nightfall-secret",
        stable_fact_id="fact-nightfall",
        subject_entity_id="prj-nightfall",
        subject_type="PROJECT",
        predicate="acquisition_price",
        object_value="900M",
        valid_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        recorded_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        classification="RESTRICTED",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    doc_pol = DocumentAccessPolicy(
        id="pol-secret-ma",
        document_id=doc.id,
        classification="RESTRICTED",
        allowed_roles=["ADMIN"],
        allowed_departments=["Security"],
        allowed_users=[],
        allowed_projects=[],
    )
    db_session.add_all([doc, doc_pol, rec_secret, rec_public, rel_secret, fact_secret])
    db_session.commit()

    emp_headers = {"Authorization": f"Bearer {security_users['emp_token']}"}

    # 1. Overview must not include restricted decision in counts or recent_decisions
    ov = client.get("/api/v1/product/overview", headers=emp_headers)
    assert ov.status_code == 200
    assert ov.json()["metrics"]["total_decisions"] == 0
    assert "Nightfall" not in str(ov.json())

    # 2. Search must not return restricted record
    srch = client.post("/api/v1/intelligence/search", json={"query": "Nightfall"}, headers=emp_headers)
    assert srch.status_code == 200
    assert srch.json()["results"] == []
    assert "900M" not in str(srch.json())
    assert "Approve Project Nightfall" not in str(srch.json())

    # 3. Graph direct node access must return 404 (not reveal existence)
    g_node = client.get(f"/api/v1/graph/entities/{rec_secret.id}", headers=emp_headers)
    assert g_node.status_code == 404

    # 4. Graph exploration from public node must not reveal restricted neighbor or edge
    g_exp = client.get(f"/api/v1/graph/explore?node_id={rec_public.id}&depth=2", headers=emp_headers)
    assert g_exp.status_code == 200
    assert "Nightfall" not in str(g_exp.json())

    # 5. Historical endpoint must not reveal restricted fact
    hist = client.get("/api/v1/history?subject_entity_id=prj-nightfall", headers=emp_headers)
    assert hist.status_code == 200
    assert hist.json()["total_count"] == 0
    assert "900M" not in str(hist.json())

    # 6. Cross-organization ADMIN must not access Acme's graph node
    other_headers = {"Authorization": f"Bearer {security_users['other_token']}"}
    g_cross = client.get(f"/api/v1/graph/entities/{rec_public.id}", headers=other_headers)
    assert g_cross.status_code == 404


def test_saved_search_and_chat_ownership_isolation(client, security_users):
    admin_headers = {"Authorization": f"Bearer {security_users['admin_token']}"}
    emp_headers = {"Authorization": f"Bearer {security_users['emp_token']}"}

    # Admin creates saved search and chat conversation
    ss = client.post(
        "/api/v1/intelligence/search/saved",
        json={"name": "Admin M&A Query", "query_text": "Nightfall"},
        headers=admin_headers,
    )
    assert ss.status_code == 201
    saved_id = ss.json()["id"]

    chat = client.post(
        "/api/v1/product/chat/conversations",
        json={"title": "Admin Confidential Chat"},
        headers=admin_headers,
    )
    assert chat.status_code == 200
    cid = chat.json()["conversation_id"]

    # Employee cannot read or delete Admin's saved search or chat
    assert client.get(f"/api/v1/intelligence/search/saved/{saved_id}", headers=emp_headers).status_code == 404
    assert client.delete(f"/api/v1/intelligence/search/saved/{saved_id}", headers=emp_headers).status_code == 404
    assert client.get(f"/api/v1/product/chat/conversations/{cid}", headers=emp_headers).status_code == 404


# ==============================================================================
# STEP 3: HISTORICAL QUESTION HANDLING TESTS
# ==============================================================================

def test_historical_ambiguous_and_unknown_project_not_guessed(db_session):
    p1 = Project(id="prj-alpha-1", project_code="ALP1", canonical_name="Alpha One", status="ACTIVE")
    p2 = Project(id="prj-alpha-2", project_code="ALP2", canonical_name="Alpha Two", status="ACTIVE")
    db_session.add_all([p1, p2])
    db_session.commit()

    svc = HistoricalIntelligenceService(db_session)

    # Unknown project must return UNRESOLVED_SUBJECT (not default to prj-cloud-mig)
    ans_unknown = svc.answer_historical_query("What was the budget for Project Zebra on 3 January 2025?")
    assert ans_unknown.uncertainty_status == "UNRESOLVED_SUBJECT"
    assert ans_unknown.clarification_needed is True
    assert ans_unknown.subject_entity_id is None

    # Ambiguous project must return AMBIGUOUS_SUBJECT
    ans_ambig = svc.answer_historical_query("What was the budget for Alpha on 3 January 2025?")
    assert ans_ambig.uncertainty_status == "AMBIGUOUS_SUBJECT"
    assert ans_ambig.clarification_needed is True
    assert len(ans_ambig.clarification_options) == 2


def test_historical_relative_date_and_no_date_and_conflicting_facts(db_session):
    p = Project(id="prj-aurora", project_code="AUR", canonical_name="Project Aurora", status="ACTIVE")
    db_session.add(p)
    ref_time = datetime(2025, 6, 15, 12, 0, 0, tzinfo=timezone.utc)

    f1 = TemporalFact(
        id="tf-aur-1",
        stable_fact_id="fact-aur-budget-1",
        subject_entity_id="prj-aurora",
        subject_type="PROJECT",
        predicate="approved_budget",
        object_value="100000",
        numeric_value=100000.0,
        valid_from=datetime(2025, 6, 1, tzinfo=timezone.utc),
        recorded_at=datetime(2025, 6, 1, tzinfo=timezone.utc),
        validation_status="SUPPORTED",
        source_document_id="doc-1",
        classification="INTERNAL",
    )
    f2 = TemporalFact(
        id="tf-aur-2",
        stable_fact_id="fact-aur-budget-2",
        subject_entity_id="prj-aurora",
        subject_type="PROJECT",
        predicate="approved_budget",
        object_value="200000",
        numeric_value=200000.0,
        valid_from=datetime(2025, 6, 1, tzinfo=timezone.utc),
        recorded_at=datetime(2025, 6, 2, tzinfo=timezone.utc),
        validation_status="SUPPORTED",
        source_document_id="doc-2",
        classification="INTERNAL",
    )
    db_session.add_all([f1, f2])
    db_session.commit()

    svc = HistoricalIntelligenceService(db_session)

    # Relative date anchored to reference_time (2025, not hardcoded 2026)
    ans_rel = svc.answer_historical_query(
        "What was the approved budget for Project Aurora yesterday?",
        reference_time=ref_time,
    )
    assert ans_rel.interpreted_valid_date.year == 2025
    assert ans_rel.uncertainty_status == "CONFLICTING_EVIDENCE"
    assert len(ans_rel.conflicting_facts) == 1
    assert set(ans_rel.historical_state["approved_budget"]) == {100000.0, 200000.0}

    # No date provided -> clarification_needed=True, CURRENT_OR_TIMELINE mode
    ans_nodate = svc.answer_historical_query("What was the budget for Project Aurora?")
    assert ans_nodate.interpretation_mode == "CURRENT_OR_TIMELINE"
    assert ans_nodate.clarification_needed is True


def test_historical_unverified_or_uncited_not_confidently_supported(db_session):
    f = TemporalFact(
        id="tf-uncited-1",
        stable_fact_id="fact-uncited",
        subject_entity_id="prj-uncited",
        subject_type="PROJECT",
        predicate="status",
        object_value="ACTIVE",
        valid_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        recorded_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        validation_status="UNVERIFIED",
        source_document_id=None,
        source_evidence_id=None,
        classification="INTERNAL",
    )
    db_session.add(f)
    db_session.commit()

    svc = HistoricalIntelligenceService(db_session)
    ans = svc.answer_historical_query("What was the status on 10 January 2025?", subject_entity_id="prj-uncited")
    assert ans.uncertainty_status == "PARTIAL_OR_UNVERIFIED_EVIDENCE"
    assert ans.uncertainty_status != "CONFIDENTLY_SUPPORTED"


# ==============================================================================
# STEP 4: AUDITABLE CORRECTIONS & DECISION TRANSITIONS
# ==============================================================================

def test_correction_authorization_evidence_and_concurrency(client, db_session, security_users):
    fact = TemporalFact(
        id="tf-corr-target",
        stable_fact_id="fact-corr-target",
        subject_entity_id="prj-corr",
        subject_type="PROJECT",
        predicate="release_day",
        object_value="Friday",
        valid_from=datetime(2025, 5, 1, tzinfo=timezone.utc),
        recorded_at=datetime(2025, 5, 1, tzinfo=timezone.utc),
        validation_status="SUPPORTED",
        confidence_score=0.95,
        source_document_id="doc-old",
        source_evidence_id="ev-old",
        classification="INTERNAL",
    )
    db_session.add(fact)
    db_session.commit()

    emp_headers = {"Authorization": f"Bearer {security_users['emp_token']}"}
    admin_headers = {"Authorization": f"Bearer {security_users['admin_token']}"}

    # 1. Unauthorized employee cannot issue correction
    res_unauth = client.post(
        "/api/v1/history/correct",
        json={"fact_id": fact.id, "new_value": "Tuesday", "correction_reason": "Unauthorized edit"},
        headers=emp_headers,
    )
    assert res_unauth.status_code == 403

    # 2. Authorized admin correcting WITHOUT new evidence gets REQUIRES_REVIEW & low confidence (does NOT copy old evidence)
    res_ok = client.post(
        "/api/v1/history/correct",
        json={"fact_id": fact.id, "new_value": "Tuesday", "correction_reason": "Review board change"},
        headers=admin_headers,
    )
    assert res_ok.status_code == 200
    body = res_ok.json()
    assert body["object_value"] == "Tuesday"
    assert body["validation_status"] == "REQUIRES_REVIEW"
    assert body["confidence_score"] < 0.5
    assert body["source_document_id"] is None
    assert body["source_evidence_id"] is None

    # 3. Duplicate / concurrent correction on already-superseded fact returns 409 Conflict
    res_dup = client.post(
        "/api/v1/history/correct",
        json={"fact_id": fact.id, "new_value": "Wednesday", "correction_reason": "Concurrent edit"},
        headers=admin_headers,
    )
    assert res_dup.status_code == 409


def test_decision_patch_cannot_bypass_approval_lifecycle(client, db_session, security_users):
    dec = CanonicalDecision(
        id="dec-patch-guard",
        title="Propose Cloud Spend",
        canonical_decision_text="Proposal to spend 50k",
        stated_status="PROPOSED",
    )
    db_session.add(dec)
    db_session.commit()

    emp_headers = {"Authorization": f"Bearer {security_users['emp_token']}"}
    admin_headers = {"Authorization": f"Bearer {security_users['admin_token']}"}

    # Employee rejected with 403
    assert client.patch(
        f"/api/v1/decisions/{dec.id}",
        json={"title": "Hacked"},
        headers=emp_headers,
    ).status_code == 403

    # Even Admin cannot set approver_id or approved_amount via PATCH
    res_bypass = client.patch(
        f"/api/v1/decisions/{dec.id}",
        json={"approver_id": "emp-ceo", "approved_amount": 50000.0},
        headers=admin_headers,
    )
    assert res_bypass.status_code == 400


# ==============================================================================
# STEP 5: INGESTION HARDENING TESTS
# ==============================================================================

def test_ingestion_streaming_size_limit_and_validation(client, security_users, monkeypatch):
    admin_headers = {"Authorization": f"Bearer {security_users['admin_token']}"}

    # 1. Oversized streaming upload rejected with 413
    monkeypatch.setattr(settings, "MAX_FILE_SIZE_BYTES", 1024)
    oversized = b"A" * 2048
    res_big = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SRC-BIG"},
        files={"file": ("big.txt", oversized, "text/plain")},
        headers=admin_headers,
    )
    assert res_big.status_code == 413

    # Restore normal limit
    monkeypatch.setattr(settings, "MAX_FILE_SIZE_BYTES", 50 * 1024 * 1024)

    # 2. Empty file rejected with 400
    res_empty = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SRC-EMPTY"},
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=admin_headers,
    )
    assert res_empty.status_code == 400

    # 3. Mislabeled .txt containing PDF magic bytes rejected with 422
    res_mislabel = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SRC-MISLABEL"},
        files={"file": ("fake.txt", b"%PDF-1.4\nfake", "text/plain")},
        headers=admin_headers,
    )
    assert res_mislabel.status_code == 422

    # 4. Malformed DOCX (valid ZIP without word/document.xml) rejected with 422
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("random.txt", "not a docx")
    res_bad_docx = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SRC-BAD-DOCX"},
        files={"file": ("bad.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        headers=admin_headers,
    )
    assert res_bad_docx.status_code == 422

    # 5. Malformed JSON rejected with 422
    res_bad_json = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SRC-BAD-JSON"},
        files={"file": ("bad.json", b"{not valid json", "application/json")},
        headers=admin_headers,
    )
    assert res_bad_json.status_code == 422

    # 6. Scan-only PDF (valid PDF page with no text) gets explicit OCR_REQUIRED status
    import fitz
    pdf_doc = fitz.open()
    pdf_doc.new_page()  # Blank/image-only page with 0 text
    scan_bytes = pdf_doc.tobytes()
    res_scan = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SRC-SCAN-PDF"},
        files={"file": ("scan.pdf", scan_bytes, "application/pdf")},
        headers=admin_headers,
    )
    assert res_scan.status_code == 201
    assert res_scan.json()["processing_status"] == "OCR_REQUIRED"


# ==============================================================================
# STEP 6: HONEST LLM CONFIGURATION TESTS
# ==============================================================================

def test_llm_provider_honesty_and_failure_modes(client, monkeypatch):
    # 1. Production forbids MockLLMProvider and missing key
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(settings, "USE_MOCK_LLM", True)
    with pytest.raises(LLMProviderError):
        get_llm_provider()

    monkeypatch.setattr(settings, "USE_MOCK_LLM", False)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    with pytest.raises(LLMProviderError):
        get_llm_provider()

    # 2. Dev with explicit gemini and missing key fails clearly (no silent fallback to mock)
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    with pytest.raises(LLMProviderError):
        get_llm_provider()

    # 3. Explicit mock mode surfaces in /health and LLMResponse.is_mock
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(settings, "USE_MOCK_LLM", True)
    prov = get_llm_provider()
    assert isinstance(prov, MockLLMProvider)
    assert prov.generate(LLMRequest(prompt="test")).is_mock is True

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["is_mock_llm"] is True

    # 4. Timeout and API key redaction in ProductionLLMProvider
    prod_prov = ProductionLLMProvider(api_key="super-secret-api-key-123", model="gemini-2.5-flash", provider_type="gemini")
    with patch("httpx.Client.post", side_effect=httpx.TimeoutException("timed out")):
        with pytest.raises(LLMTimeoutError):
            prod_prov.generate(LLMRequest(prompt="test"))

    with patch("httpx.Client.post", side_effect=RuntimeError("Error at https://api?key=super-secret-api-key-123")):
        with pytest.raises(LLMProviderError) as exc_info:
            prod_prov.generate(LLMRequest(prompt="test"))
        assert "super-secret-api-key-123" not in str(exc_info.value)
        assert "[REDACTED]" in str(exc_info.value)
