from fastapi import status


def test_api_extraction_full_lifecycle(client, seed_org_data, sample_pdf_bytes):
    # 1. Ingest document via Layer 1
    upload_res = client.post(
        "/api/v1/ingestion/upload",
        data={
            "source_id": "API-EXT-001",
            "title": "Layer 3 API Extraction Test",
            "owner": "Alex Morgan",
            "project_id": "PRJ-ATLAS",
        },
        files={"file": ("atlas_extraction.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == status.HTTP_201_CREATED
    doc_id = upload_res.json()["document_id"]

    # 2. Process Layer 2 context
    client.post(f"/api/v1/context/process/{doc_id}")

    # 3. Process AI Extraction via POST /api/v1/extraction/process/{document_id}
    ext_res = client.post(f"/api/v1/extraction/process/{doc_id}")
    assert ext_res.status_code == status.HTTP_200_OK
    data = ext_res.json()
    assert data["document_id"] == doc_id
    assert data["status"] == "COMPLETED"
    assert "claims" in data
    assert "decisions" in data
    assert "events" in data
    assert "entity_mentions" in data
    assert "rationales" in data
    assert "evidence_records" in data
    assert "candidate_relationships" in data
    assert "quality_metrics" in data

    run_id = data["extraction_run_id"]

    # 4. GET /api/v1/extraction/documents/{document_id}
    doc_ext_res = client.get(f"/api/v1/extraction/documents/{doc_id}")
    assert doc_ext_res.status_code == status.HTTP_200_OK
    assert doc_ext_res.json()["document_id"] == doc_id

    # 5. GET /api/v1/extraction/status/{document_id}
    stat_res = client.get(f"/api/v1/extraction/status/{doc_id}")
    assert stat_res.status_code == status.HTTP_200_OK
    assert stat_res.json()["status"] == "COMPLETED"
    assert stat_res.json()["document_id"] == doc_id

    # 6. GET /api/v1/extraction/claims
    claims_res = client.get(f"/api/v1/extraction/claims?document_id={doc_id}")
    assert claims_res.status_code == status.HTTP_200_OK
    assert isinstance(claims_res.json(), list)

    # 7. GET /api/v1/extraction/decisions
    dec_res = client.get(f"/api/v1/extraction/decisions?document_id={doc_id}")
    assert dec_res.status_code == status.HTTP_200_OK
    assert isinstance(dec_res.json(), list)

    # 8. GET /api/v1/extraction/events
    events_res = client.get(f"/api/v1/extraction/events?document_id={doc_id}")
    assert events_res.status_code == status.HTTP_200_OK
    assert isinstance(events_res.json(), list)

    # 9. GET /api/v1/extraction/entities
    entities_res = client.get(f"/api/v1/extraction/entities?document_id={doc_id}")
    assert entities_res.status_code == status.HTTP_200_OK
    assert isinstance(entities_res.json(), list)

    # 10. GET /api/v1/extraction/rationales
    rat_res = client.get(f"/api/v1/extraction/rationales?document_id={doc_id}")
    assert rat_res.status_code == status.HTTP_200_OK
    assert isinstance(rat_res.json(), list)

    # 11. GET /api/v1/extraction/evidence
    ev_res = client.get(f"/api/v1/extraction/evidence?document_id={doc_id}")
    assert ev_res.status_code == status.HTTP_200_OK
    assert isinstance(ev_res.json(), list)

    # 12. GET /api/v1/extraction/relationships
    rels_res = client.get(f"/api/v1/extraction/relationships?document_id={doc_id}")
    assert rels_res.status_code == status.HTTP_200_OK
    assert isinstance(rels_res.json(), list)

    # 13. GET /api/v1/extraction/runs/{run_id}
    run_res = client.get(f"/api/v1/extraction/runs/{run_id}")
    assert run_res.status_code == status.HTTP_200_OK
    assert run_res.json()["id"] == run_id
    assert run_res.json()["status"] == "COMPLETED"

    # 14. POST /api/v1/extraction/runs/{run_id}/retry
    retry_res = client.post(f"/api/v1/extraction/runs/{run_id}/retry")
    assert retry_res.status_code == status.HTTP_200_OK
    assert retry_res.json()["status"] == "COMPLETED"


def test_api_extraction_batch(client, seed_org_data, sample_pdf_bytes):
    # Ingest 2 documents
    res1 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "BATCH-EXT-1", "title": "Batch Doc 1"},
        files={"file": ("batch1.pdf", sample_pdf_bytes, "application/pdf")},
    )
    res2 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "BATCH-EXT-2", "title": "Batch Doc 2"},
        files={"file": ("batch2.pdf", sample_pdf_bytes, "application/pdf")},
    )
    doc_id1 = res1.json()["document_id"]
    doc_id2 = res2.json()["document_id"]

    batch_res = client.post(
        "/api/v1/extraction/batch",
        json={"document_ids": [doc_id1, doc_id2]},
    )
    assert batch_res.status_code == status.HTTP_200_OK
    batch_data = batch_res.json()
    assert batch_data["total_processed"] == 2
    assert batch_data["successful"] == 2
    assert batch_data["failed"] == 0
    assert len(batch_data["results"]) == 2


def test_api_extraction_denies_unauthorized_access(client, sample_pdf_bytes):
    # Ingest a restricted document
    upload_res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "SEC-EXT-001", "title": "Highly Restricted Compensation and Salary Review"},
        files={"file": ("restricted.pdf", sample_pdf_bytes, "application/pdf")},
    )
    doc_id = upload_res.json()["document_id"]

    # Explicitly set RESTRICTED classification in Layer 2
    client.post(f"/api/v1/context/process/{doc_id}?classification=RESTRICTED")

    # Unauthorized caller trying to extract
    headers_unauth = {"Authorization": "Bearer guest_token"}
    ext_res = client.post(f"/api/v1/extraction/process/{doc_id}", headers=headers_unauth)
    assert ext_res.status_code in [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN]

    # Unauthorized caller trying to read document extraction
    get_res = client.get(f"/api/v1/extraction/documents/{doc_id}", headers=headers_unauth)
    assert get_res.status_code in [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN]
