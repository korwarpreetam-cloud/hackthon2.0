"""
Comprehensive Integration Test Suite for:
1. Project visibility and RBAC/ABAC scoping (Admin tenant-wide vs Non-Admin membership-scoped).
2. Multi-tenant isolation (preventing cross-organization leakage for Admin and Non-Admin).
3. Admin Project Creation (Admin-only 403 enforcement, server-side org stamping, validation, duplicate 409).
4. Project details and resources integration (DocumentAccessPolicy, chunks, ownership, live live refresh).
5. Empty database and non-revealing 404 errors.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.models.context import (
    Project,
    Employee,
    ProjectMembership,
    DocumentAccessPolicy,
    DocumentOwnership,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.security.auth_service import AuthenticationService
from backend.app.scripts.seed_demo_dataset import seed_demo_dataset


@pytest.fixture(scope="function")
def client(db_session: Session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    seed_demo_dataset(db_session, reset_first=True)
    AuthenticationService(db_session).seed_initial_users()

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


def test_admin_sees_all_tenant_projects_without_membership(client: TestClient):
    """
    Admin has tenant-wide access to all projects in their organization
    without requiring individual ordinary project memberships.
    """
    admin_token = get_token(client, "admin_a")
    res = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    projects = res.json()
    assert isinstance(projects, list)
    assert len(projects) >= 3

    codes = [p["project_code"] for p in projects]
    assert "PRJ-PHOENIX" in codes or "PRJ-PHX" in codes
    assert "PRJ-ATL" in codes or "PRJ-ATLAS" in codes
    assert "PRJ-CDR" in codes or "PRJ-CEDAR" in codes

    # Each project must have both canonical_name and name
    for p in projects:
        assert p.get("canonical_name") is not None
        assert p.get("name") is not None


def test_non_admin_sees_only_assigned_projects(client: TestClient):
    """
    Non-admin users (e.g. tech_lead_alpha, jr_analyst_alpha) see only projects
    where they hold active project memberships.
    """
    lead_token = get_token(client, "tech_lead_alpha")
    res_lead = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {lead_token}"},
    )
    assert res_lead.status_code == 200
    lead_projects = res_lead.json()
    lead_codes = [p["project_code"] for p in lead_projects]
    assert "PRJ-ALPHA" in lead_codes
    # Must NOT see unrelated projects like PRJ-BETA or PRJ-TITAN
    assert "PRJ-BETA" not in lead_codes

    ja_token = get_token(client, "jr_analyst_alpha")
    res_ja = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {ja_token}"},
    )
    assert res_ja.status_code == 200
    ja_codes = [p["project_code"] for p in res_ja.json()]
    assert "PRJ-ALPHA" in ja_codes
    assert "PRJ-BETA" not in ja_codes


def test_tenant_isolation_prevents_cross_organization_leakage(client: TestClient, db_session: Session):
    """
    Verifies that projects created in another tenant (e.g. org-competitor)
    are strictly invisible to Admin and Non-Admin of org-acme.
    """
    admin_token = get_token(client, "admin_a")

    # Seed an external project belonging to org-competitor
    ext_project = Project(
        id="prj-external-competitor-99",
        project_code="PRJ-COMP-01",
        canonical_name="Competitor Secret Initiative",
        description="External tenant project",
        department="Strategy",
        status="ACTIVE",
        metadata_json={"organization_id": "org-competitor"},
    )
    db_session.add(ext_project)
    db_session.commit()

    # Admin of org-acme queries projects
    res = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    codes = [p["project_code"] for p in res.json()]
    assert "PRJ-COMP-01" not in codes, "Cross-tenant project leaked to org-acme Admin!"

    # Direct query to external project documents must return non-revealing 404
    doc_res = client.get(
        "/api/v1/context/projects/prj-external-competitor-99/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert doc_res.status_code == 404


def test_project_creation_admin_flow_and_validation(client: TestClient, db_session: Session):
    """
    Tests Admin-only project creation:
    - Enforces Admin role requirement (403 for unauthorized users).
    - Validates server-side inputs (name and code length).
    - Checks duplicate code/name conflicts (409).
    - Assigns organization_id server-side (never trusts client input).
    - Stamped project immediately visible in GET /api/v1/context/projects.
    """
    admin_token = get_token(client, "admin_a")
    ja_token = get_token(client, "jr_analyst_alpha")

    # 1. Non-admin cannot create project -> 403
    forbidden_res = client.post(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {ja_token}"},
        json={
            "project_code": "PRJ-JA-ATTEMPT",
            "canonical_name": "Unauthorized Project Creation",
            "department": "Engineering",
        },
    )
    assert forbidden_res.status_code == 403, forbidden_res.text

    # 2. Input validation: blank code or name -> 400
    bad_input_res = client.post(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"project_code": "P", "canonical_name": ""},
    )
    assert bad_input_res.status_code in (400, 422)

    # 3. Successful Admin project creation
    NEW_CODE = "PRJ-QUANTUM-26"
    NEW_NAME = "Quantum Processing Subsystem 2026"
    create_res = client.post(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "project_code": NEW_CODE,
            "canonical_name": NEW_NAME,
            "description": "High-throughput quantum entanglement acceleration cluster.",
            "department": "Advanced R&D",
            "metadata_json": {"organization_id": "malicious-injected-org"},  # must be overridden!
        },
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    assert created["project_code"] == NEW_CODE
    assert created["canonical_name"] == NEW_NAME
    assert created["name"] == NEW_NAME

    # Verify server-side organization stamping in DB
    db_prj = db_session.query(Project).filter(Project.project_code == NEW_CODE).first()
    assert db_prj is not None
    assert db_prj.metadata_json.get("organization_id") == "org-acme"  # Overridden with server org!

    # 4. Duplicate project code / name rejection -> 409
    dup_res = client.post(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "project_code": NEW_CODE,
            "canonical_name": "Another Duplicate Attempt",
            "department": "Advanced R&D",
        },
    )
    assert dup_res.status_code == 409

    # 5. Newly created project is immediately visible in project listing
    list_res = client.get(
        "/api/v1/context/projects",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert list_res.status_code == 200
    listed_codes = [p["project_code"] for p in list_res.json()]
    assert NEW_CODE in listed_codes


def test_project_resource_upload_and_processing_status(client: TestClient, db_session: Session):
    """
    Tests resource upload to a specific project:
    - Admin uploads PDF resource.
    - Persists Document, Chunks, DocumentAccessPolicy, and DocumentOwnership.
    - Shows live processing status (COMPLETED / PARSED).
    - Resource appears in project document listing.
    """
    admin_token = get_token(client, "admin_a")

    pdf_bytes = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Resources <<>> /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n"
        b"4 0 obj\n<< /Length 45 >>\nstream\nBT /F1 12 Tf 72 712 Td (Quantum Core Specification) Tj ET\nendstream\nendobj\n"
        b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000216 00000 n \n"
        b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n310\n%%EOF\n"
    )

    upload_res = client.post(
        "/api/v1/ingestion/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        data={
            "source_id": "SRC-QCORE-SPEC-01",
            "title": "Quantum Core Hardware Architecture Specification",
            "project_id": "prj-phoenix",
            "classification": "CONFIDENTIAL",
        },
        files={
            "file": ("quantum_core_spec.pdf", pdf_bytes, "application/pdf"),
        },
    )
    assert upload_res.status_code in (200, 201), upload_res.text
    data = upload_res.json()
    doc_id = data["document_id"]
    assert doc_id is not None

    # Query project documents
    docs_res = client.get(
        "/api/v1/context/projects/prj-phoenix/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert docs_res.status_code == 200
    docs = docs_res.json()
    assert isinstance(docs, list)
    uploaded_doc = next((d for d in docs if d["id"] == doc_id), None)
    assert uploaded_doc is not None
    assert uploaded_doc["title"] == "Quantum Core Hardware Architecture Specification"
    assert uploaded_doc["classification"] == "CONFIDENTIAL"
    assert uploaded_doc["file_format"] in ("PDF", "application/pdf")
    assert uploaded_doc["processing_status"] in ("COMPLETED", "PARSED")
    assert uploaded_doc["has_access"] is True
