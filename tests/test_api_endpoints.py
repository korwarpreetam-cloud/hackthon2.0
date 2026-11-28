import io
from fastapi import status


def test_api_upload_pdf(client, sample_pdf_bytes):
    response = client.post(
        "/api/v1/ingestion/upload",
        data={
            "source_id": "API-PDF-001",
            "title": "API Uploaded PDF",
            "owner": "Infrastructure",
            "project_id": "PROJ-INFRA",
        },
        files={"file": ("architecture.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["source_id"] == "API-PDF-001"
    assert data["source_type"] == "PDF"
    assert data["processing_status"] == "COMPLETED"
    assert len(data["chunks"]) >= 2
    assert "document_id" in data


def test_api_upload_empty_file_rejected(client):
    response = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "API-EMPTY-001"},
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "empty" in response.json()["detail"].lower()


def test_api_upload_corrupted_pdf_rejected(client):
    response = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "API-CORRUPT-001"},
        files={"file": ("bad.pdf", b"%PDF-corrupted-stream-invalid", "application/pdf")},
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_api_batch_upload(client, sample_csv_bytes, sample_txt_bytes):
    response = client.post(
        "/api/v1/ingestion/batch",
        data={"source_prefix": "BATCH-TEST"},
        files=[
            ("files", ("data.csv", sample_csv_bytes, "text/csv")),
            ("files", ("notes.txt", sample_txt_bytes, "text/plain")),
        ],
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 2
    assert data["successful"] == 2
    assert data["failed"] == 0


def test_api_ingest_message(client):
    message_payload = {
        "message_id": "SLACK-4411",
        "sender": "lead-architect",
        "recipient": "engineering-all",
        "channel": "announcements",
        "content": "Layer 1 Document Understanding is now deployed to staging.",
        "subject": "System Launch",
    }
    response = client.post(
        "/api/v1/ingestion/message?source_id=MSG-SOURCE-01",
        json=message_payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["source_id"] == "MSG-SOURCE-01"
    assert data["source_type"] == "MESSAGE"
    assert "Layer 1 Document Understanding" in data["cleaned_text"]


def test_api_ingest_meeting(client):
    meeting_payload = {
        "meeting_title": "Platform Review Sync",
        "date": "2026-11-26T14:00:00Z",
        "participants": ["Dana", "Evan"],
        "segments": [
            {"speaker": "Dana", "text": "Are all 17 requirements verified?"},
            {"speaker": "Evan", "text": "Yes, all automated tests are passing."},
        ],
        "action_items": ["Proceed with Layer 2 integration"],
    }
    response = client.post(
        "/api/v1/ingestion/meeting?source_id=MEET-SYNC-01",
        json=meeting_payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["source_id"] == "MEET-SYNC-01"
    assert data["source_type"] == "MEETING"


def test_api_list_get_chunks_and_versions(client, sample_txt_bytes):
    # Upload document
    upload_res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_id": "NAV-TEST-001", "title": "Navigation Test Document"},
        files={"file": ("nav.txt", sample_txt_bytes, "text/plain")},
    )
    doc_id = upload_res.json()["document_id"]

    # 1. List documents
    list_res = client.get("/api/v1/ingestion/documents?limit=10")
    assert list_res.status_code == status.HTTP_200_OK
    assert len(list_res.json()) >= 1

    # 2. Get document metadata
    meta_res = client.get(f"/api/v1/ingestion/documents/{doc_id}")
    assert meta_res.status_code == status.HTTP_200_OK
    assert meta_res.json()["document_id"] == doc_id
    assert meta_res.json()["source_id"] == "NAV-TEST-001"

    # 3. Get document chunks
    chunks_res = client.get(f"/api/v1/ingestion/documents/{doc_id}/chunks")
    assert chunks_res.status_code == status.HTTP_200_OK
    assert len(chunks_res.json()) >= 1
    assert chunks_res.json()[0]["document_id"] == doc_id

    # 4. Get document versions
    versions_res = client.get(f"/api/v1/ingestion/documents/{doc_id}/versions")
    assert versions_res.status_code == status.HTTP_200_OK
    assert len(versions_res.json()) >= 1

    # 5. Get document status
    status_res = client.get(f"/api/v1/ingestion/status/{doc_id}")
    assert status_res.status_code == status.HTTP_200_OK
    assert status_res.json()["processing_status"] == "COMPLETED"

    # 6. Delete (soft-delete / archive)
    del_res = client.delete(f"/api/v1/ingestion/documents/{doc_id}")
    assert del_res.status_code == status.HTTP_200_OK
    assert del_res.json()["status"] == "archived"

    # List without archived should omit it
    active_res = client.get("/api/v1/ingestion/documents?include_archived=false&source_id=NAV-TEST-001")
    assert len(active_res.json()) == 0
