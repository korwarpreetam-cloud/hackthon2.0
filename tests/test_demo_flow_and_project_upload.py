"""
Integration and regression test suite for demo login flow, RBAC project listing,
admin resource upload, classification/ownership policies, and temporal/graph query routing.
"""

import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import Base, get_db
from backend.app.models.context import Project, Employee, ProjectMembership, DocumentAccessPolicy, DocumentOwnership
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.security import UserAccount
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
    # Seed dataset first, then baseline authentication personas and reconstruction scenario
    seed_demo_dataset(db_session, reset_first=True)
    AuthenticationService(db_session).seed_initial_users()
    HistoricalReconstructionService(db_session).seed_demonstration_scenario()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_login_flow_and_token_validation(client: TestClient):
    """Tests authentication endpoint with valid, invalid, and revoked credentials."""
    # 1. Valid Admin Login
    res = client.post(
        "/api/v1/security/login",
        json={"username": "admin_a", "password": "MissingContext2026!"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "ADMIN"
    assert data["user"]["username"] == "admin_a"

    admin_token = data["access_token"]

    # Verify /security/me with Bearer token
    me_res = client.get(
        "/api/v1/security/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["username"] == "admin_a"
    assert me_data["role"] == "ADMIN"

    # 2. Invalid Password
    bad_pw_res = client.post(
        "/api/v1/security/login",
        json={"username": "admin_a", "password": "WrongPassword2026!"},
    )
    assert bad_pw_res.status_code == 401
    assert "Invalid username or password" in bad_pw_res.json()["detail"]

    # 3. Non-existent User
    missing_user_res = client.post(
        "/api/v1/security/login",
        json={"username": "non_existent_user", "password": "MissingContext2026!"},
    )
    assert missing_user_res.status_code == 401

    # 4. Deactivated / Revoked User
    revoked_res = client.post(
        "/api/v1/security/login",
        json={"username": "revoked_user", "password": "MissingContext2026!"},
    )
    assert revoked_res.status_code == 403
    assert "Account has been deactivated" in revoked_res.json()["detail"]


def test_project_listing_rbac_scoping(client: TestClient):
    """Verifies that projects are listed dynamically and scoped to caller memberships."""
    # Login as Admin
    admin_login = client.post(
        "/api/v1/security/login",
        json={"username": "admin_a", "password": "MissingContext2026!"},
    ).json()
    admin_token = admin_login["access_token"]

    # Admin sees all projects
    res_admin = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_admin.status_code == 200
    admin_projects = res_admin.json()
    assert len(admin_projects) >= 3
    codes = [p["project_code"] for p in admin_projects]
    assert "PRJ-PHX" in codes or "PRJ-PHOENIX" in codes
    assert "PRJ-ATL" in codes or "PRJ-ATLAS" in codes
    assert "PRJ-CDR" in codes or "PRJ-CEDAR" in codes

    # Login as Tech Lead (assigned to Alpha)
    lead_login = client.post(
        "/api/v1/security/login",
        json={"username": "tech_lead_alpha", "password": "MissingContext2026!"},
    ).json()
    lead_token = lead_login["access_token"]

    res_lead = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {lead_token}"},
    )
    assert res_lead.status_code == 200
    lead_projects = res_lead.json()
    lead_codes = [p["project_code"] for p in lead_projects]
    assert "PRJ-ALPHA" in lead_codes


def test_admin_project_resource_upload_end_to_end(client: TestClient, db_session: Session):
    """
    Tests admin uploading a PDF project resource:
    - Ingests file, stores Document, Chunks, DocumentAccessPolicy, and DocumentOwnership.
    - Document appears in GET /api/v1/context/projects/{project_id}/documents.
    """
    # 1. Login as Admin
    admin_login = client.post(
        "/api/v1/security/login",
        json={"username": "admin_a", "password": "MissingContext2026!"},
    ).json()
    admin_token = admin_login["access_token"]

    # Simple valid PDF content
    pdf_content = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Resources <<>> /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n"
        b"4 0 obj\n<< /Length 55 >>\nstream\nBT /F1 12 Tf 72 712 Td (Phoenix Architecture Decision Record) Tj ET\nendstream\nendobj\n"
        b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000216 00000 n \n"
        b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n320\n%%EOF\n"
    )

    upload_res = client.post(
        "/api/v1/ingestion/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        data={
            "source_id": "SRC-PHX-ADR-099",
            "title": "Phoenix Architecture Decision Record 2026",
            "project_id": "prj-phoenix",
            "classification": "CONFIDENTIAL",
        },
        files={
            "file": ("phoenix_adr_099.pdf", pdf_content, "application/pdf"),
        },
    )
    assert upload_res.status_code in (200, 201), upload_res.text
    upload_data = upload_res.json()
    doc_id = upload_data["document_id"]
    assert len(upload_data["chunks"]) >= 1

    # Verify DocumentAccessPolicy was persisted in DB
    policy = db_session.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == doc_id).first()
    assert policy is not None
    assert policy.classification == "CONFIDENTIAL"
    assert "ADMIN" in policy.allowed_roles

    # Verify DocumentOwnership was persisted
    ownership = db_session.query(DocumentOwnership).filter(DocumentOwnership.document_id == doc_id).first()
    assert ownership is not None
    assert ownership.ownership_role == "UPLOADER"
    assert ownership.person_id in ("emp-admin-a", "usr-admin-01")

    # Verify document listing for project prj-phoenix
    docs_res = client.get(
        "/api/v1/context/projects/prj-phoenix/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert docs_res.status_code == 200
    docs_data = docs_res.json()
    doc_titles = [d["title"] for d in (docs_data if isinstance(docs_data, list) else docs_data.get("documents", []))]
    assert "Phoenix Architecture Decision Record 2026" in doc_titles


def test_unauthorized_upload_denial(client: TestClient):
    """Verifies that Junior Analyst cannot upload documents (RBAC enforcement)."""
    ja_login = client.post(
        "/api/v1/security/login",
        json={"username": "jr_analyst_alpha", "password": "MissingContext2026!"},
    ).json()
    ja_token = ja_login["access_token"]

    text_file = io.BytesIO(b"Confidential proposal draft")

    res = client.post(
        "/api/v1/ingestion/upload",
        headers={"Authorization": f"Bearer {ja_token}"},
        data={
            "source_id": "SRC-UNAUTH-01",
            "title": "Unauthorized Proposal",
            "project_id": "prj-phoenix",
            "classification": "CONFIDENTIAL",
        },
        files={
            "file": ("unauth.txt", text_file, "text/plain"),
        },
    )
    assert res.status_code == 403
    detail = res.json()["detail"].lower()
    assert "not authorized" in detail or "denied" in detail


def test_upload_size_limit_rejection(client: TestClient):
    """Verifies that files exceeding 25 MB are rejected with 413 Payload Too Large."""
    admin_login = client.post(
        "/api/v1/security/login",
        json={"username": "admin_a", "password": "MissingContext2026!"},
    ).json()
    admin_token = admin_login["access_token"]

    # Create oversized payload simulating >25MB
    large_file = io.BytesIO(b"A" * (26 * 1024 * 1024))

    res = client.post(
        "/api/v1/ingestion/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        data={
            "source_id": "SRC-OVERSIZE",
            "title": "Massive File",
            "project_id": "prj-phoenix",
        },
        files={
            "file": ("massive.txt", large_file, "text/plain"),
        },
    )
    assert res.status_code == 413
    assert "exceeds maximum allowed size" in res.json()["detail"]


def test_history_reconstruction_alias_resolution(client: TestClient):
    """Verifies that history endpoints resolve project code PRJ-CLOUD and ID prj-cloud-mig consistently."""
    # 1. Query by ID
    res_id = client.get("/api/v1/history/entities/prj-cloud-mig")
    assert res_id.status_code == 200
    data_id = res_id.json()
    assert data_id["subject_entity_id"] == "prj-cloud-mig"
    assert data_id["canonical_name"] == "Cloud Migration 2026"
    assert len(data_id["active_facts"]) >= 1

    # 2. Query by Project Code
    res_code = client.get("/api/v1/history/entities/PRJ-CLOUD")
    assert res_code.status_code == 200
    data_code = res_code.json()
    assert data_code["canonical_name"] == "Cloud Migration 2026"
    assert len(data_code["active_facts"]) >= 1


def test_knowledge_graph_project_root_traversal(client: TestClient):
    """Verifies knowledge graph exploration centering on a project root."""
    admin_login = client.post(
        "/api/v1/security/login",
        json={"username": "admin_a", "password": "MissingContext2026!"},
    ).json()
    admin_token = admin_login["access_token"]

    res = client.get(
        "/api/v1/graph/explore?project_id=PRJ-PHX",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "nodes" in data
    assert "relationships" in data
    node_ids = [n["id"] for n in data["nodes"]]
    assert any("phx" in nid.lower() or "phoenix" in nid.lower() for nid in node_ids)
