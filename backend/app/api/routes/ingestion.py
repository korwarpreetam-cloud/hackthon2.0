import json
from typing import List, Optional
from datetime import datetime
from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File,
    Form,
    Query,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.exceptions import (
    IngestionError,
    FileValidationError,
    FileSizeLimitError,
    UnsupportedFormatError,
    CorruptedFileError,
)
from backend.app.api.deps import get_current_user_or_dev
from backend.app.ingestion.schemas import (
    SourceType,
    Layer2DocumentOutput,
    DocumentMetadataResponse,
    DocumentChunkResponse,
    DocumentVersionResponse,
    DocumentStatusResponse,
    BatchIngestResponse,
    BatchIngestItemResponse,
    MessagePayload,
    MeetingPayload,
)
from backend.app.ingestion.document_service import document_service

router = APIRouter(prefix="/ingestion", tags=["Document Ingestion - Layer 1"])


@router.post(
    "/upload",
    response_model=Layer2DocumentOutput,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process an individual document",
)
async def upload_document(
    file: UploadFile = File(...),
    source_id: str = Form(..., description="Unique organizational record ID (e.g. DOC-001)"),
    title: Optional[str] = Form(None, description="Document title if known"),
    source_type: Optional[SourceType] = Form(None, description="Explicit source type override"),
    owner: Optional[str] = Form(None, description="Document author or department"),
    project_id: Optional[str] = Form(None, description="Associated project code"),
    version_number: Optional[int] = Form(None, description="Explicit version number"),
    recorded_at: Optional[datetime] = Form(None, description="Timestamp when recorded"),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    """
    Ingests an individual file (PDF, DOCX, CSV, TXT, JSON).
    Transforms it into structured chunks and metadata, yielding standardized Layer 2 output.
    """
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file '{file.filename}' is empty (0 bytes).",
        )

    try:
        output = document_service.ingest_document(
            db=db,
            content=content,
            filename=file.filename or "uploaded_file",
            source_id=source_id,
            content_type=file.content_type,
            source_type=source_type,
            title=title,
            owner=owner,
            project_id=project_id,
            version_number=version_number,
            recorded_at=recorded_at,
        )
        return output
    except (FileValidationError, FileSizeLimitError, UnsupportedFormatError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except CorruptedFileError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post(
    "/batch",
    response_model=BatchIngestResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch upload and ingestion",
)
async def batch_upload_documents(
    files: List[UploadFile] = File(...),
    source_prefix: str = Form("BATCH", description="Prefix for generated source_ids"),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    """
    Ingests multiple documents in a single batch request.
    Processes each document with isolated error boundaries.
    """
    results: List[BatchIngestItemResponse] = []
    successful = 0
    failed = 0

    for idx, f in enumerate(files):
        source_id = f"{source_prefix}-{idx + 1}"
        content = await f.read()

        try:
            output = document_service.ingest_document(
                db=db,
                content=content,
                filename=f.filename or f"item_{idx + 1}",
                source_id=source_id,
                content_type=f.content_type,
            )
            results.append(
                BatchIngestItemResponse(
                    filename=f.filename or "unknown",
                    source_id=source_id,
                    document_id=output.document_id,
                    status="SUCCESS",
                )
            )
            successful += 1
        except Exception as e:
            failed += 1
            results.append(
                BatchIngestItemResponse(
                    filename=f.filename or "unknown",
                    source_id=source_id,
                    status="FAILED",
                    error=str(e),
                )
            )

    return BatchIngestResponse(
        total=len(files),
        successful=successful,
        failed=failed,
        results=results,
    )


@router.post(
    "/message",
    response_model=Layer2DocumentOutput,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest structured message or email export",
)
def ingest_message(
    payload: MessagePayload,
    source_id: str = Query(..., description="Organizational record ID"),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    """
    Ingests a structured chat/email message payload directly.
    """
    content_bytes = json.dumps(payload.model_dump(mode="json")).encode("utf-8")
    try:
        return document_service.ingest_document(
            db=db,
            content=content_bytes,
            filename=f"message_{payload.message_id}.json",
            source_id=source_id,
            source_type=SourceType.MESSAGE,
            title=payload.subject or f"Message from {payload.sender}",
            recorded_at=payload.timestamp,
        )
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/meeting",
    response_model=Layer2DocumentOutput,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest structured meeting notes or transcript",
)
def ingest_meeting(
    payload: MeetingPayload,
    source_id: str = Query(..., description="Organizational record ID"),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    """
    Ingests a structured meeting record directly.
    """
    content_bytes = json.dumps(payload.model_dump(mode="json")).encode("utf-8")
    try:
        return document_service.ingest_document(
            db=db,
            content=content_bytes,
            filename=f"meeting_{payload.meeting_title}.json",
            source_id=source_id,
            source_type=SourceType.MEETING,
            title=payload.meeting_title,
            recorded_at=payload.date,
        )
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/documents",
    response_model=List[DocumentMetadataResponse],
    summary="List ingested documents with pagination",
)
def list_documents(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    source_type: Optional[str] = Query(None),
    source_id: Optional[str] = Query(None),
    include_archived: bool = Query(False),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    docs, _ = document_service.list_documents(
        db=db,
        skip=skip,
        limit=limit,
        source_type=source_type,
        source_id=source_id,
        include_archived=include_archived,
    )
    return docs


@router.get(
    "/documents/{document_id}",
    response_model=DocumentMetadataResponse,
    summary="Retrieve document metadata",
)
def get_document_metadata(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return document_service.get_document_metadata(db=db, document_id=document_id)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/documents/{document_id}/chunks",
    response_model=List[DocumentChunkResponse],
    summary="Retrieve document chunks",
)
def get_document_chunks(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return document_service.get_document_chunks(db=db, document_id=document_id)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/documents/{document_id}/versions",
    response_model=List[DocumentVersionResponse],
    summary="Retrieve document version history",
)
def get_document_versions(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return document_service.get_document_versions(db=db, document_id=document_id)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/status/{document_id}",
    response_model=DocumentStatusResponse,
    summary="Retrieve processing status",
)
def get_processing_status(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return document_service.get_processing_status(db=db, document_id=document_id)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_200_OK,
    summary="Safely archive / soft-delete a document",
)
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        document_service.soft_delete_document(db=db, document_id=document_id)
        return {"status": "archived", "document_id": document_id}
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
