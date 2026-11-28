from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.models.knowledge_store import KnowledgeIngestionRun, KnowledgeRecord
from backend.app.validation.schemas import Layer5ValidatedKnowledgeOutput
from backend.app.validation.validation_service import ValidationService
from backend.app.knowledge_store.knowledge_store_service import KnowledgeStoreService
from backend.app.knowledge_store.schemas import (
    KnowledgeRecordDTO,
    KnowledgeEvidenceLinkDTO,
    KnowledgeVersionDTO,
    KnowledgeTimelineEventDTO,
    KnowledgeGraphViewDTO,
    KnowledgeRelationshipDTO,
    KnowledgeSearchQueryDTO,
    KnowledgeSearchResultDTO,
    KnowledgeReconciliationReportDTO,
    KnowledgeIngestionSummaryDTO,
    Layer6KnowledgeStoreOutput,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.knowledge_store.exceptions import (
    KnowledgeStoreError,
    KnowledgeIngestionError,
    KnowledgeRecordNotFoundError,
    KnowledgeSecurityError,
)

router = APIRouter(prefix="/knowledge-store", tags=["Unified Organizational Knowledge Store - Layer 6"])


@router.post("/ingest", response_model=Layer6KnowledgeStoreOutput, status_code=status.HTTP_201_CREATED)
def ingest_validated_knowledge(
    payload: Layer5ValidatedKnowledgeOutput,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Ingests validated knowledge structures emitted by Layer 5 into
    the Unified Organizational Knowledge Store.
    """
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub")

    try:
        return service.ingest_validated_knowledge(
            validated_output=payload,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )
    except KnowledgeSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except KnowledgeIngestionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Ingestion failed: {str(e)}")


@router.post("/ingest/{document_id}", response_model=Layer6KnowledgeStoreOutput, status_code=status.HTTP_201_CREATED)
def ingest_document_by_id(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Executes or loads latest Layer 5 validation for document_id and
    ingests into the Unified Organizational Knowledge Store.
    """
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub")

    try:
        val_service = ValidationService(db)
        val_output = val_service.get_latest_validation_output(document_id)
        if not val_output:
            # Run validation first
            val_output = val_service.process_validation(document_id)

        ks_service = KnowledgeStoreService(db)
        return ks_service.ingest_validated_knowledge(
            validated_output=val_output,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )
    except KnowledgeSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/ingestion/{run_id}", response_model=KnowledgeIngestionSummaryDTO)
def get_ingestion_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves ingestion run summary by run ID."""
    run = db.query(KnowledgeIngestionRun).filter(KnowledgeIngestionRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ingestion run {run_id} not found.")

    return KnowledgeIngestionSummaryDTO(
        ingestion_run_id=run.id,
        document_id=run.document_id,
        status=run.status,
        records_created=run.records_created,
        records_updated=run.records_updated,
        records_unchanged=run.records_unchanged,
        records_archived=run.records_archived,
        versions_created=run.versions_created,
        relationships_created=run.relationships_created,
        evidence_links_created=run.evidence_links_created,
        duration_seconds=run.duration_seconds,
    )


@router.get("/records", response_model=List[KnowledgeRecordDTO])
def list_knowledge_records(
    record_type: Optional[str] = Query(None),
    project_id: Optional[str] = Query(None),
    lifecycle_status: Optional[str] = Query(None),
    validation_status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Lists knowledge records with filtering, pagination, and RBAC."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return service.query_records(
        record_type=record_type,
        project_id=project_id,
        lifecycle_status=lifecycle_status,
        validation_status=validation_status,
        caller_role=caller_role,
        limit=limit,
        offset=offset,
    )


@router.get("/records/{record_id}", response_model=KnowledgeRecordDTO)
def get_knowledge_record(
    record_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves a single KnowledgeRecord by ID."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        return service.get_record(record_id, caller_role=caller_role)
    except KnowledgeRecordNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except KnowledgeSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/records/{record_id}/history", response_model=List[KnowledgeVersionDTO])
def get_record_history(
    record_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves version snapshot history for a KnowledgeRecord."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        service.get_record(record_id, caller_role=caller_role)  # check access
        versions = service.temporal_service.get_record_version_history(record_id)
        return [
            KnowledgeVersionDTO(
                id=v.id,
                knowledge_record_id=v.knowledge_record_id,
                version_number=v.version_number,
                change_type=v.change_type,
                change_reason=v.change_reason,
                state_snapshot_json=v.state_snapshot_json or {},
                effective_from=v.effective_from,
                effective_to=v.effective_to,
                recorded_at=v.recorded_at,
                created_at=v.created_at,
            )
            for v in versions
        ]
    except KnowledgeRecordNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except KnowledgeSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/records/{record_id}/provenance", response_model=List[KnowledgeEvidenceLinkDTO])
def get_record_provenance(
    record_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves evidence and provenance links for a KnowledgeRecord."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        rec = service.get_record(record_id, caller_role=caller_role)
        return rec.evidence_links
    except KnowledgeRecordNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except KnowledgeSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/decisions/{decision_id}/timeline", response_model=List[KnowledgeTimelineEventDTO])
def get_decision_timeline(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves historical lifecycle timeline of a decision."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        return service.get_decision_timeline(decision_id, caller_role=caller_role)
    except KnowledgeRecordNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except KnowledgeSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/graph/{node_id}", response_model=KnowledgeGraphViewDTO)
def get_graph_subgraph(
    node_id: str,
    max_depth: int = Query(2, ge=1, le=5),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves subgraph starting from node_id up to max_depth."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    allowed = service.access_service.get_allowed_classifications(caller_role)
    return service.graph_service.traverse_subgraph(
        start_node_id=node_id,
        max_depth=max_depth,
        allowed_classifications=allowed,
    )


@router.get("/graph/{node_id}/neighbors", response_model=List[KnowledgeRelationshipDTO])
def get_graph_neighbors(
    node_id: str,
    relationship_type: Optional[str] = Query(None),
    direction: str = Query("BOTH", pattern="^(IN|OUT|BOTH)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves immediate relationship edges connected to node_id."""
    service = KnowledgeStoreService(db)
    edges = service.graph_service.get_neighbors(
        node_id=node_id,
        relationship_type=relationship_type,
        direction=direction,
    )
    return [
        KnowledgeRelationshipDTO(
            id=e.id,
            source_record_id=e.source_record_id,
            source_node_type=e.source_node_type,
            target_record_id=e.target_record_id,
            target_node_type=e.target_node_type,
            relationship_type=e.relationship_type,
            confidence=e.confidence,
            lifecycle_status=e.lifecycle_status,
            effective_from=e.effective_from,
            effective_to=e.effective_to,
            created_at=e.created_at,
        )
        for e in edges
    ]


@router.post("/search", response_model=KnowledgeSearchResultDTO)
def search_knowledge_store(
    query: KnowledgeSearchQueryDTO,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Executes metadata and text search across the Knowledge Store."""
    service = KnowledgeStoreService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return service.search_records(query, caller_role=caller_role)


@router.get("/integrity", response_model=KnowledgeReconciliationReportDTO)
def check_knowledge_integrity(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Runs a live consistency and integrity audit across the Knowledge Store."""
    service = KnowledgeStoreService(db)
    return service.reconciliation_service.run_reconciliation()


@router.post("/reconciliation", response_model=KnowledgeReconciliationReportDTO)
def trigger_reconciliation(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Triggers reconciliation across the Knowledge Store."""
    service = KnowledgeStoreService(db)
    return service.reconciliation_service.run_reconciliation()
