from fastapi import status


def test_api_context_full_lifecycle(client, seed_org_data, sample_pdf_bytes):
    # 1. Ingest document via Layer 1
    upload_res = client.post(
        "/api/v1/ingestion/upload",
        data={
            "source_id": "API-CTX-001",
            "title": "API Context Test Plan",
            "owner": "Alex Morgan",
            "project_id": "PRJ-ATLAS",
        },
        files={"file": ("atlas_api.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == status.HTTP_201_CREATED
    doc_id = upload_res.json()["document_id"]

    # 2. Process Context via Layer 2 POST /api/v1/context/process/{id}
    proc_res = client.post(f"/api/v1/context/process/{doc_id}")
    assert proc_res.status_code == status.HTTP_200_OK
    data = proc_res.json()
    assert data["document_id"] == doc_id
    assert data["processing_status"] == "COMPLETED"
    assert "employee_mentions" in data
    assert "project_associations" in data
    assert "temporal_context" in data
    assert "version_context" in data
    assert "related_records" in data

    # 3. GET /api/v1/context/documents/{id}
    get_res = client.get(f"/api/v1/context/documents/{doc_id}")
    assert get_res.status_code == status.HTTP_200_OK
    assert get_res.json()["document_id"] == doc_id

    # 4. GET /api/v1/context/documents/{id}/employees
    emps_res = client.get(f"/api/v1/context/documents/{doc_id}/employees")
    assert emps_res.status_code == status.HTTP_200_OK
    assert isinstance(emps_res.json(), list)

    # 5. GET /api/v1/context/documents/{id}/projects
    prjs_res = client.get(f"/api/v1/context/documents/{doc_id}/projects")
    assert prjs_res.status_code == status.HTTP_200_OK
    assert len(prjs_res.json()) >= 1
    assert any(p["project_code"] == "PRJ-ATLAS" for p in prjs_res.json())

    # 6. GET /api/v1/context/documents/{id}/relationships
    rels_res = client.get(f"/api/v1/context/documents/{doc_id}/relationships")
    assert rels_res.status_code == status.HTTP_200_OK
    assert isinstance(rels_res.json(), list)

    # 7. GET /api/v1/context/documents/{id}/permissions
    perms_res = client.get(f"/api/v1/context/documents/{doc_id}/permissions")
    assert perms_res.status_code == status.HTTP_200_OK
    assert perms_res.json()["classification"] in ["INTERNAL", "CONFIDENTIAL", "PUBLIC", "RESTRICTED"]

    # 8. GET /api/v1/context/status/{id}
    status_res = client.get(f"/api/v1/context/status/{doc_id}")
    assert status_res.status_code == status.HTTP_200_OK
    assert status_res.json()["processing_status"] == "COMPLETED"


def test_api_ad_hoc_entity_resolutions(client, seed_org_data):
    # Employee resolution
    res_emp = client.post(
        "/api/v1/context/resolve/employee",
        json={"query_text": "EMP001"},
    )
    assert res_emp.status_code == status.HTTP_200_OK
    assert res_emp.json()["employee_id"] == "EMP001"
    assert res_emp.json()["resolution_status"] == "RESOLVED"

    # Project resolution
    res_prj = client.post(
        "/api/v1/context/resolve/project",
        json={"query_text": "PRJ-ATLAS"},
    )
    assert res_prj.status_code == status.HTTP_200_OK
    assert res_prj.json()["project_code"] == "PRJ-ATLAS"
    assert res_prj.json()["resolution_status"] == "RESOLVED"


def test_api_canonical_creation(client):
    # Create new Employee
    new_emp_res = client.post(
        "/api/v1/context/employees",
        json={
            "employee_id": "EMP999",
            "canonical_name": "Jordan Lee",
            "email": "jordan.lee@company.internal",
            "department": "Security",
            "role_title": "CISO",
            "aliases": ["jlee", "Jordan"],
        },
    )
    assert new_emp_res.status_code == status.HTTP_201_CREATED
    assert new_emp_res.json()["employee_id"] == "EMP999"

    # Create new Project (Admin role)
    new_prj_res = client.post(
        "/api/v1/context/projects",
        headers={"X-User-Role": "ADMIN"},
        json={
            "project_code": "PRJ-SHIELD",
            "canonical_name": "Project Shield",
            "description": "Zero trust network architecture",
            "department": "Security",
            "aliases": ["Shield"],
        },
    )
    assert new_prj_res.status_code == status.HTTP_201_CREATED
    assert new_prj_res.json()["project_code"] == "PRJ-SHIELD"


def test_api_permission_enforcement_denies_unauthorized(client, sample_txt_bytes):
    # Upload and mark restricted
    up_res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "CONF-01", "title": "Confidential Security Audit"},
        files={"file": ("audit.txt", sample_txt_bytes, "text/plain")},
    )
    doc_id = up_res.json()["document_id"]

    # Process with explicit RESTRICTED classification
    proc_res = client.post(f"/api/v1/context/process/{doc_id}?classification=RESTRICTED")
    assert proc_res.status_code == status.HTTP_200_OK

    # Try to access as unprivileged guest
    get_res = client.get(
        f"/api/v1/context/documents/{doc_id}",
        headers={"Authorization": "Bearer token_guest_user"},
    )
    assert get_res.status_code in [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN]
