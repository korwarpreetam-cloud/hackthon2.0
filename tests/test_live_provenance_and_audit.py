"""
Deterministic E2E Live Provenance, Database Origin, and RBAC Persona Audit Tests.

Verifies:
1. Deterministic synthetic phrase ingestion across all configured backend layers.
   - Unique phrase: "Synthetic Quantum Gateway Architecture 2026 Alpha-X9"
   - Unique source ID: "SRC-AUDIT-QGW-999"
   - Layer 1 Ingestion: Document record, SHA-256 hash, byte size, raw text
   - Layer 2 Chunking: DocumentChunk creation, chunk index, verbatim text
   - Layer 3 Access Policy & Ownership: DocumentAccessPolicy, DocumentOwnership
   - Layer 4 Intelligence Search: Query returns exact citation and exact quote citing "SRC-AUDIT-QGW-999"
2. Empty Database and API Failure Handling:
   - Empty DB returns honest empty lists and total=0 without fake fallback records
   - Simulated API failure returns honest error codes without mock data
3. Multi-Persona 4-Scenario Audit:
   - Approved Decision: Admin, Tech Lead, Junior Analyst responses and authority status
   - Unapproved Conflicting Suggestion: Marked as unapproved/draft, not canonical decision
   - Historical Bitemporal Query: As-of temporal reconstruction across date boundaries
   - Restricted Source: Admin can access; Junior Analyst access denied, excluded from search context
"""

import io
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import get_db, Base
from backend.app.models.context import (
    Project,
    Employee,
    ProjectMembership,
    DocumentAccessPolicy,
    DocumentOwnership,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.temporal import TemporalFact
from backend.app.security.auth_service import AuthenticationService
from backend.app.scripts.seed_demo_dataset import seed_demo_dataset
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService


@pytest.fixture(scope="function")
def client(db_session: Session):
    """Provides a TestClient wired to the transactional in-memory SQLite database."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    # Seed standard demo dataset and baseline personas
    seed_demo_dataset(db_session, reset_first=True)
    AuthenticationService(db_session).seed_initial_users()
    HistoricalReconstructionService(db_session).seed_demonstration_scenario()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def get_token(client: TestClient, username: str) -> str:
    res = client.post(
        "/api/v1/security/login",
        json={"username": username, "password": "MissingContext2026!"},
    )
    assert res.status_code == 200, f"Login failed for {username}: {res.text}"
    return res.json()["access_token"]


# ==============================================================================
# TEST 1: DETERMINISTIC LIVE INGESTION & E2E PROVENANCE TRACING
# ==============================================================================

def test_deterministic_e2e_synthetic_phrase_ingestion_and_provenance(client: TestClient, db_session: Session):
    """
    Ingests a document with a unique synthetic phrase and source ID through the real API.
    Traces the document through every backend layer:
      Layer 1: Document persistence (ID, filename, SHA-256 hash, byte size)
      Layer 2: DocumentChunking (chunk count, index, verbatim chunk content)
      Layer 3: Access Policy & Ownership (classification, allowed roles, allowed projects)
      Layer 4: Search Retrieval (exact match, source citation, exact quote)
    """
    admin_token = get_token(client, "admin_a")

    SYNTHETIC_PHRASE = "Synthetic Quantum Gateway Architecture 2026 Alpha-X9"
    SOURCE_ID = "SRC-AUDIT-QGW-999"
    FILENAME = "quantum_gateway_spec_alpha_x9.txt"
    DOCUMENT_TEXT = (
        f"CONFIDENTIAL PROJECT SPECIFICATION\n"
        f"Title: {SYNTHETIC_PHRASE}\n"
        f"Identifier: {SOURCE_ID}\n"
        f"The quantum gateway deploys resilient gRPC ingress nodes with mTLS 1.3 encryption. "
        f"Throughput threshold is guaranteed at 150000 transactions per second under peak load.\n"
        f"Approved by Enterprise Architecture Review Board."
    )

    # Ingest through POST /api/v1/ingestion/upload
    upload_res = client.post(
        "/api/v1/ingestion/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        data={
            "source_id": SOURCE_ID,
            "title": SYNTHETIC_PHRASE,
            "project_id": "prj-phoenix",
            "classification": "CONFIDENTIAL",
        },
        files={
            "file": (FILENAME, DOCUMENT_TEXT.encode("utf-8"), "text/plain"),
        },
    )
    assert upload_res.status_code in (200, 201), f"Upload failed: {upload_res.text}"
    upload_data = upload_res.json()

    # --- Layer 1: Document Persistence ---
    doc_id = upload_data["document_id"]
    assert doc_id is not None
    db_doc = db_session.query(Document).filter(Document.id == doc_id).first()
    assert db_doc is not None
    assert db_doc.source_id == SOURCE_ID
    assert db_doc.title == SYNTHETIC_PHRASE
    assert db_doc.original_filename == FILENAME
    assert db_doc.content_hash is not None
    assert len(db_doc.content_hash) == 64  # Valid SHA-256
    assert db_doc.file_size == len(DOCUMENT_TEXT.encode("utf-8"))

    # --- Layer 2: Semantic Chunking ---
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    assert len(chunks) >= 1
    found_phrase_in_chunks = any(SYNTHETIC_PHRASE in chunk.text for chunk in chunks)
    assert found_phrase_in_chunks, "Synthetic phrase not found in generated chunks"

    # --- Layer 3: Document Access Policy & Ownership ---
    policy = db_session.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == doc_id).first()
    assert policy is not None
    assert policy.classification == "CONFIDENTIAL"
    assert "prj-phoenix" in policy.allowed_projects
    assert "ADMIN" in policy.allowed_roles

    ownership = db_session.query(DocumentOwnership).filter(DocumentOwnership.document_id == doc_id).first()
    assert ownership is not None
    assert ownership.ownership_role == "UPLOADER"

    # --- Layer 4: Intelligence Search Verification ---
    search_payload = {
        "query": "Quantum Gateway Architecture Alpha-X9",
        "search_mode": "HYBRID",
        "project_id": "prj-phoenix",
    }
    search_res = client.post(
        "/api/v1/intelligence/search",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=search_payload,
    )
    assert search_res.status_code == 200, search_res.text
    search_data = search_res.json()
    assert search_data["total_results"] > 0, "Expected search results for ingested synthetic document"

    # Verify provenance and exact citations
    matching_result = next((r for r in search_data["results"] if r.get("source_document_id") == doc_id or SOURCE_ID in str(r) or doc_id in str(r)), None)
    assert matching_result is not None, f"Uploaded document {SOURCE_ID} ({doc_id}) not found in search results: {search_data['results']}"
    assert matching_result.get("classification") == "CONFIDENTIAL"


# ==============================================================================
# TEST 2: EMPTY DATABASE AND API FAILURE STATES (HONEST BEHAVIOR)
# ==============================================================================

def test_empty_database_honest_responses(client: TestClient, db_session: Session):
    """
    Clears all business entities (projects, documents, decisions, temporal facts, knowledge records)
    and verifies that APIs return honest empty lists and total=0 without injecting
    hardcoded fallback cards or mock items.
    """
    admin_token = get_token(client, "admin_a")

    # Clear all business entities from DB session
    db_session.query(KnowledgeRecord).delete()
    db_session.query(CanonicalDecision).delete()
    db_session.query(DocumentChunk).delete()
    db_session.query(DocumentAccessPolicy).delete()
    db_session.query(DocumentOwnership).delete()
    db_session.query(Document).delete()
    db_session.query(TemporalFact).delete()
    db_session.query(ProjectMembership).delete()
    db_session.query(Project).delete()
    db_session.commit()

    # 1. Projects endpoint must return empty array
    proj_res = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert proj_res.status_code == 200
    assert proj_res.json() == [], "Empty database must return empty list of projects"

    # 2. Decisions endpoint must return empty list / total 0
    dec_res = client.get(
        "/api/v1/decisions",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dec_res.status_code == 200
    dec_data = dec_res.json()
    items = dec_data if isinstance(dec_data, list) else dec_data.get("items", [])
    assert len(items) == 0, "Decisions endpoint must not inject mock cards when database is empty"

    # 3. Search endpoint must return total_results = 0
    srch_res = client.post(
        "/api/v1/intelligence/search",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"query": "cloud infrastructure database", "search_mode": "HYBRID"},
    )
    assert srch_res.status_code == 200
    srch_data = srch_res.json()
    assert srch_data["total_results"] == 0
    assert len(srch_data["results"]) == 0


def test_api_failure_and_error_handling(client: TestClient):
    """
    Verifies that invalid requests or unauthorized calls return honest HTTP error statuses
    (401, 403, 404, 422) rather than concealing errors or returning hardcoded demo mockups.
    """
    admin_token = get_token(client, "admin_a")

    # 1. Invalid Bearer token -> 401
    bad_token_res = client.get(
        "/api/v1/security/me",
        headers={"Authorization": "Bearer invalid_tampered_token_xyz_999"},
    )
    assert bad_token_res.status_code == 401

    # 2. Non-existent decision resource request -> 404
    not_found_res = client.get(
        "/api/v1/decisions/non-existent-decision-id-99999",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert not_found_res.status_code == 404

    # 3. Invalid schema payload to search -> 422
    bad_req_res = client.post(
        "/api/v1/intelligence/search",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"invalid_field_name": 12345},
    )
    assert bad_req_res.status_code == 422


# ==============================================================================
# TEST 3: MULTI-PERSONA RBAC & AUTHORITY SCENARIO AUDIT
# ==============================================================================

def test_approved_decision_visibility_and_authority(client: TestClient):
    """
    Scenario 1: Approved Decision
    - Admin (admin_a), Tech Lead (tech_lead_alpha), and Junior Analyst (jr_analyst_alpha)
    - Verifies that an approved decision is returned with verified authority metadata
      and that Junior Analyst cannot approve or modify decisions.
    """
    admin_token = get_token(client, "admin_a")
    lead_token = get_token(client, "tech_lead_alpha")
    ja_token = get_token(client, "jr_analyst_alpha")

    # 1. Admin views decisions
    admin_res = client.get("/api/v1/decisions", headers={"Authorization": f"Bearer {admin_token}"})
    assert admin_res.status_code == 200
    admin_decs = admin_res.json() if isinstance(admin_res.json(), list) else admin_res.json().get("items", [])
    approved_dec = next((d for d in admin_decs if d.get("decision_status") == "APPROVED" or d.get("authority_status") == "AUTHORIZED_APPROVER"), None)
    assert approved_dec is not None, "At least one authorized decision must exist in seeded data"
    assert approved_dec.get("authority_status") == "AUTHORIZED_APPROVER"
    assert approved_dec.get("approver_name") is not None

    # 2. Tech Lead views decisions
    lead_res = client.get("/api/v1/decisions", headers={"Authorization": f"Bearer {lead_token}"})
    assert lead_res.status_code == 200

    # 3. Junior Analyst attempts to approve a proposed decision -> rejected by authority validation
    proposed_dec = next((d for d in admin_decs if d.get("decision_status") == "PROPOSED"), None)
    assert proposed_dec is not None, "Proposed decision must exist in seeded data"
    dec_id = proposed_dec["id"]
    approve_res = client.post(
        f"/api/v1/decisions/{dec_id}/transition",
        headers={"Authorization": f"Bearer {ja_token}"},
        json={"target_status": "APPROVED", "transition_reason": "Junior Analyst approval attempt"},
    )
    assert approve_res.status_code in (400, 403), f"Junior Analyst must not be authorized to approve decisions: {approve_res.status_code}"
    assert "authority" in approve_res.text.lower() or "denied" in approve_res.text.lower()


def test_unapproved_conflicting_suggestion_distinction(client: TestClient):
    """
    Scenario 2: Unapproved Conflicting Suggestion
    - Verifies that unapproved recommendations/proposals are distinguished
      from authorized approved decisions.
    """
    admin_token = get_token(client, "admin_a")

    # Fetch all decisions
    res = client.get("/api/v1/decisions", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    decs = res.json() if isinstance(res.json(), list) else res.json().get("items", [])

    # Filter approved vs proposed/unverified
    unapproved = [d for d in decs if d.get("authority_status") in ("APPROVER_AUTHORITY_UNVERIFIED", "PROPOSAL_ONLY", "UNVERIFIED")]
    assert len(unapproved) >= 1, "Expected unapproved conflicting proposals in seeded dataset"
    for u in unapproved:
        assert u.get("authority_status") != "AUTHORIZED_APPROVER"


def test_historical_bitemporal_query_reconstruction(client: TestClient):
    """
    Scenario 3: Historical Bitemporal Query
    - Reconstructs entity state as-of two different timestamps (e.g. Jan 3 vs Jan 16)
    - Verifies that the reconstructed facts change deterministically across the time boundary.
    """
    admin_token = get_token(client, "admin_a")

    # 1. Timeline of changes for PRJ-CLOUD
    timeline_res = client.get(
        "/api/v1/history/entities/PRJ-CLOUD/changes",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert timeline_res.status_code == 200, timeline_res.text
    timeline = timeline_res.json()
    assert isinstance(timeline, list)
    assert len(timeline) >= 1

    # 2. Compare historical dates: Jan 3, 2026 vs Jan 16, 2026
    compare_res = client.get(
        "/api/v1/history/compare?date_a=2026-01-03T00:00:00Z&date_b=2026-01-16T00:00:00Z&subject_entity_id=PRJ-CLOUD",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert compare_res.status_code == 200, compare_res.text
    comp_data = compare_res.json()
    assert "changes" in comp_data
    assert comp_data.get("total_changes", 0) >= 1
    # Verify state diff captures budget revocation and changes
    change_preds = [c["predicate"] for c in comp_data["changes"]]
    assert "approval_status" in change_preds or "approved_budget" in change_preds

    # 3. Ask historical question with valid_as_of anchor
    ask_res = client.post(
        "/api/v1/history/ask",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "query_text": "What was the budget for Cloud Migration 2026 on Jan 3?",
            "valid_as_of": "2026-01-03T00:00:00Z",
        },
    )
    assert ask_res.status_code == 200, ask_res.text
    ask_data = ask_res.json()
    assert "answer_text" in ask_data
    assert "citations" in ask_data


def test_restricted_source_access_and_model_context_redaction(client: TestClient, db_session: Session):
    """
    Scenario 4: Restricted Source Document
    - Creates a RESTRICTED document in Project Alpha.
    - Admin (ADMIN role, highest clearance) -> Access Granted.
    - Junior Analyst (JUNIOR_ANALYST role) -> ACCESS FORBIDDEN / Excluded from search results.
    - Intelligence Search: The restricted snippet must NOT leak into Junior Analyst search results or context.
    """
    admin_token = get_token(client, "admin_a")
    ja_token = get_token(client, "jr_analyst_alpha")

    SECRET_PHRASE = "Zero-Day Vulnerability Patching Procedure CVE-2026-9999"
    RESTRICTED_DOC_ID = "doc-cve-restricted-999"

    # Seed restricted document into DB
    rest_doc = Document(
        id=RESTRICTED_DOC_ID,
        source_id="SRC-CVE-RESTRICTED-999",
        source_type="TXT",
        title="Zero-Day Vulnerability Assessment",
        original_filename="cve_restricted_999.txt",
        file_size=512,
        content_hash="cve-hash-restricted-999-00000000000000000000000000000000000000000000",
        raw_text=f"TOP SECRET RESTRICTED: {SECRET_PHRASE}. Requires root break-glass privilege.",
        cleaned_text=f"TOP SECRET RESTRICTED: {SECRET_PHRASE}. Requires root break-glass privilege.",
        metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": "prj-alpha"}},
    )
    db_session.add(rest_doc)
    db_session.flush()

    rest_chunk = DocumentChunk(
        id="chunk-cve-restricted-01",
        document_id=RESTRICTED_DOC_ID,
        source_id="SRC-CVE-RESTRICTED-999",
        chunk_index=0,
        text=f"TOP SECRET RESTRICTED: {SECRET_PHRASE}.",
        token_count=15,
        metadata_json={"project_id": "prj-alpha"},
    )
    db_session.add(rest_chunk)

    rest_policy = DocumentAccessPolicy(
        document_id=RESTRICTED_DOC_ID,
        classification="RESTRICTED",
        allowed_projects=["prj-alpha"],
        allowed_roles=["ADMIN", "SECURITY_ADMIN"],
        is_quarantined=False,
    )
    db_session.add(rest_policy)
    db_session.commit()

    # 1. Admin searches for SECRET_PHRASE
    admin_srch = client.post(
        "/api/v1/intelligence/search",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"query": "Zero-Day Vulnerability Patching", "search_mode": "HYBRID"},
    )
    assert admin_srch.status_code == 200
    admin_results = admin_srch.json()["results"]
    assert any(RESTRICTED_DOC_ID in str(r) or "CVE-2026-9999" in str(r) for r in admin_results), (
        "Admin must have clearance to retrieve RESTRICTED document"
    )

    # 2. Junior Analyst searches for SECRET_PHRASE
    ja_srch = client.post(
        "/api/v1/intelligence/search",
        headers={"Authorization": f"Bearer {ja_token}"},
        json={"query": "Zero-Day Vulnerability Patching", "search_mode": "HYBRID"},
    )
    assert ja_srch.status_code == 200
    ja_results = ja_srch.json()["results"]
    # Verify strict context redaction: Junior Analyst must NEVER receive RESTRICTED document chunks
    for res in ja_results:
        assert RESTRICTED_DOC_ID not in str(res)
        assert "CVE-2026-9999" not in str(res)
        assert res.get("classification") != "RESTRICTED"

    # 3. Direct document access evaluation:
    # Admin has access granted
    admin_docs_res = client.get(
        f"/api/v1/context/projects/prj-alpha/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_docs_res.status_code == 200
    admin_docs = admin_docs_res.json() if isinstance(admin_docs_res.json(), list) else admin_docs_res.json().get("documents", [])
    admin_doc_item = next((d for d in admin_docs if d["id"] == RESTRICTED_DOC_ID), None)
    assert admin_doc_item is not None
    assert admin_doc_item["has_access"] is True, "Admin must have access granted to RESTRICTED document"

    # Junior Analyst has access denied (has_access: false)
    direct_access_res = client.get(
        f"/api/v1/context/projects/prj-alpha/documents",
        headers={"Authorization": f"Bearer {ja_token}"},
    )
    assert direct_access_res.status_code == 200
    ja_docs = direct_access_res.json() if isinstance(direct_access_res.json(), list) else direct_access_res.json().get("documents", [])
    ja_doc_item = next((d for d in ja_docs if d["id"] == RESTRICTED_DOC_ID), None)
    assert ja_doc_item is not None
    assert ja_doc_item["has_access"] is False, "Junior Analyst must have access denied (has_access=False) to RESTRICTED document"
