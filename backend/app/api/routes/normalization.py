import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.normalization.schemas import (
    Layer4NormalizedKnowledgeOutput,
    CanonicalEntityRecord,
    NormalizedClaimRecord,
    CanonicalDecisionRecord,
    CanonicalEventRecord,
    NormalizedRelationshipRecord,
    ConflictCandidateRecord,
    ProvenanceLink,
)
from backend.app.models.normalization import (
    NormalizationRun,
    CanonicalEntity,
    NormalizedClaim,
    CanonicalDecision,
    CanonicalEvent,
    NormalizedRelationship,
    ConflictCandidate,
    NormalizationReviewQueue,
    ProvenanceRecord,
)
from backend.app.normalization.normalization_service import NormalizationService
from backend.app.normalization.exceptions import (
    NormalizationError,
    PermissionPropagationError,
)

router = APIRouter(prefix="/normalization", tags=["Normalization & Entity Resolution - Layer 4"])


class BatchNormalizationRequest(BaseModel):
    document_ids: List[str] = Field(..., min_length=1, max_length=50)


class BatchNormalizationResponse(BaseModel):
    total_processed: int
    successful: int
    failed: int
    results: List[Layer4NormalizedKnowledgeOutput]
    errors: Dict[str, str] = Field(default_factory=dict)


class NormalizationRunResponse(BaseModel):
    id: str
    document_id: Optional[str] = None
    status: str
    quality_metrics: Dict[str, Any]
    error_message: Optional[str] = None
    created_at: Any
    completed_at: Optional[Any] = None


@router.post(
    "/process/{document_id}",
    response_model=Layer4NormalizedKnowledgeOutput,
    status_code=status.HTTP_200_OK,
    summary="Normalize knowledge and resolve entities for a document",
)
def process_document_normalization(
    document_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = NormalizationService(db)
    try:
        return service.process_document(document_id=document_id, caller_auth=user)
    except PermissionPropagationError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except NormalizationError as e:
        if "not found" in str(e).lower():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post(
    "/batch",
    response_model=BatchNormalizationResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch normalize multiple documents",
)
def batch_normalize_documents(
    payload: BatchNormalizationRequest,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = NormalizationService(db)
    results = []
    errors = {}

    for doc_id in payload.document_ids:
        try:
            res = service.process_document(document_id=doc_id, caller_auth=user)
            results.append(res)
        except Exception as e:
            errors[doc_id] = str(e)

    return BatchNormalizationResponse(
        total_processed=len(payload.document_ids),
        successful=len(results),
        failed=len(errors),
        results=results,
        errors=errors,
    )


@router.get(
    "/documents/{document_id}",
    response_model=Layer4NormalizedKnowledgeOutput,
    summary="Get latest normalized knowledge output for a document",
)
def get_document_normalized_output(
    document_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = NormalizationService(db)
    try:
        service.check_permissions(document_id=document_id, caller_auth=user)
    except PermissionPropagationError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except NormalizationError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    # Check latest completed run
    run = (
        db.query(NormalizationRun)
        .filter(NormalizationRun.document_id == document_id, NormalizationRun.status == "COMPLETED")
        .order_by(desc(NormalizationRun.created_at))
        .first()
    )
    if not run:
        # If no completed run exists yet, run it on the fly
        return service.process_document(document_id=document_id, caller_auth=user)

    # Otherwise assemble from service
    return service.process_document(document_id=document_id, caller_auth=user)


@router.get(
    "/status/{document_id}",
    response_model=NormalizationRunResponse,
    summary="Get latest normalization status for a document",
)
def get_document_normalization_status(
    document_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = NormalizationService(db)
    try:
        service.check_permissions(document_id=document_id, caller_auth=user)
    except PermissionPropagationError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except NormalizationError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    run = (
        db.query(NormalizationRun)
        .filter(NormalizationRun.document_id == document_id)
        .order_by(desc(NormalizationRun.created_at))
        .first()
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No normalization run found")

    return NormalizationRunResponse(
        id=run.id,
        document_id=run.document_id,
        status=run.status,
        quality_metrics=run.quality_metrics or {},
        error_message=run.error_message,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.get(
    "/runs/{run_id}",
    response_model=NormalizationRunResponse,
    summary="Get normalization run by ID",
)
def get_normalization_run(
    run_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    run = db.query(NormalizationRun).filter(NormalizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    if run.document_id:
        service = NormalizationService(db)
        try:
            service.check_permissions(document_id=run.document_id, caller_auth=user)
        except PermissionPropagationError as e:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    return NormalizationRunResponse(
        id=run.id,
        document_id=run.document_id,
        status=run.status,
        quality_metrics=run.quality_metrics or {},
        error_message=run.error_message,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.post(
    "/runs/{run_id}/retry",
    response_model=Layer4NormalizedKnowledgeOutput,
    summary="Retry a failed normalization run",
)
def retry_normalization_run(
    run_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    run = db.query(NormalizationRun).filter(NormalizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    if not run.document_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot retry run without document_id")

    service = NormalizationService(db)
    try:
        return service.process_document(document_id=run.document_id, caller_auth=user)
    except PermissionPropagationError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get(
    "/entities",
    summary="Query canonical entities",
)
def list_canonical_entities(
    entity_type: Optional[str] = Query(None),
    resolution_status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(CanonicalEntity)
    if entity_type:
        query = query.filter(CanonicalEntity.entity_type == entity_type)
    if resolution_status:
        query = query.filter(CanonicalEntity.resolution_status == resolution_status)
    if search:
        query = query.filter(CanonicalEntity.canonical_name.ilike(f"%{search}%"))

    entities = query.limit(limit).all()
    prov_mgr = NormalizationService(db).prov_mgr

    return [
        {
            "id": e.id,
            "entity_type": e.entity_type,
            "canonical_name": e.canonical_name,
            "aliases": e.aliases or [],
            "external_ids": e.external_ids or {},
            "resolution_status": e.resolution_status,
            "resolution_method": e.resolution_method,
            "confidence_score": e.confidence_score,
            "classification": e.classification,
            "department_id": e.department_id,
            "provenance_links": [p.model_dump() for p in prov_mgr.get_provenance_links(e.id, "ENTITY")],
        }
        for e in entities
    ]


@router.get(
    "/claims",
    summary="Query normalized claims",
)
def list_normalized_claims(
    predicate: Optional[str] = Query(None),
    subject_entity_id: Optional[str] = Query(None),
    normalization_status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(NormalizedClaim)
    if predicate:
        query = query.filter(NormalizedClaim.predicate == predicate)
    if subject_entity_id:
        query = query.filter(NormalizedClaim.subject_entity_id == subject_entity_id)
    if normalization_status:
        query = query.filter(NormalizedClaim.normalization_status == normalization_status)

    claims = query.limit(limit).all()
    prov_mgr = NormalizationService(db).prov_mgr

    return [
        {
            "id": c.id,
            "canonical_claim_text": c.canonical_claim_text,
            "subject_entity_id": c.subject_entity_id,
            "predicate": c.predicate,
            "object_entity_id": c.object_entity_id,
            "object_value": c.object_value,
            "object_unit": c.object_unit,
            "object_numeric_value": c.object_numeric_value,
            "temporal_anchor": c.temporal_anchor,
            "normalization_status": c.normalization_status,
            "confidence_score": c.confidence_score,
            "fingerprint": c.fingerprint,
            "classification": c.classification,
            "provenance_links": [p.model_dump() for p in prov_mgr.get_provenance_links(c.id, "CLAIM")],
        }
        for c in claims
    ]


@router.get(
    "/decisions",
    summary="Query canonical decisions",
)
def list_canonical_decisions(
    stated_status: Optional[str] = Query(None),
    maker_entity_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(CanonicalDecision)
    if stated_status:
        query = query.filter(CanonicalDecision.stated_status == stated_status)
    if maker_entity_id:
        query = query.filter(CanonicalDecision.maker_entity_id == maker_entity_id)

    decisions = query.limit(limit).all()
    prov_mgr = NormalizationService(db).prov_mgr

    return [
        {
            "id": d.id,
            "title": d.title,
            "canonical_decision_text": d.canonical_decision_text,
            "maker_entity_id": d.maker_entity_id,
            "stated_status": d.stated_status,
            "scope": d.scope,
            "resolution_status": d.resolution_status,
            "previous_decision_id": d.previous_decision_id,
            "classification": d.classification,
            "provenance_links": [p.model_dump() for p in prov_mgr.get_provenance_links(d.id, "DECISION")],
        }
        for d in decisions
    ]


@router.get(
    "/events",
    summary="Query canonical events",
)
def list_canonical_events(
    event_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(CanonicalEvent)
    if event_type:
        query = query.filter(CanonicalEvent.event_type == event_type)

    events = query.limit(limit).all()
    prov_mgr = NormalizationService(db).prov_mgr

    return [
        {
            "id": ev.id,
            "title": ev.title,
            "canonical_description": ev.canonical_description,
            "event_type": ev.event_type,
            "occurred_date": ev.occurred_date,
            "temporal_anchor": ev.temporal_anchor,
            "primary_entity_id": ev.primary_entity_id,
            "resolution_status": ev.resolution_status,
            "classification": ev.classification,
            "provenance_links": [p.model_dump() for p in prov_mgr.get_provenance_links(ev.id, "EVENT")],
        }
        for ev in events
    ]


@router.get(
    "/relationships",
    summary="Query normalized relationships",
)
def list_normalized_relationships(
    relationship_type: Optional[str] = Query(None),
    source_entity_id: Optional[str] = Query(None),
    target_entity_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(NormalizedRelationship)
    if relationship_type:
        query = query.filter(NormalizedRelationship.relationship_type == relationship_type)
    if source_entity_id:
        query = query.filter(NormalizedRelationship.source_entity_id == source_entity_id)
    if target_entity_id:
        query = query.filter(NormalizedRelationship.target_entity_id == target_entity_id)

    rels = query.limit(limit).all()
    prov_mgr = NormalizationService(db).prov_mgr

    return [
        {
            "id": r.id,
            "source_entity_id": r.source_entity_id,
            "relationship_type": r.relationship_type,
            "target_entity_id": r.target_entity_id,
            "status": r.status,
            "confidence_score": r.confidence_score,
            "temporal_anchor": r.temporal_anchor,
            "classification": r.classification,
            "provenance_links": [p.model_dump() for p in prov_mgr.get_provenance_links(r.id, "RELATIONSHIP")],
        }
        for r in rels
    ]


@router.get(
    "/conflicts",
    summary="Query conflict candidates",
)
def list_conflict_candidates(
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    record_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(ConflictCandidate)
    if category:
        query = query.filter(ConflictCandidate.category == category)
    if status:
        query = query.filter(ConflictCandidate.status == status)
    if record_type:
        query = query.filter(ConflictCandidate.record_type == record_type)

    conflicts = query.limit(limit).all()
    return [
        {
            "id": c.id,
            "category": c.category,
            "status": c.status,
            "primary_record_id": c.primary_record_id,
            "conflicting_record_id": c.conflicting_record_id,
            "record_type": c.record_type,
            "description": c.description,
            "detection_rationale": c.detection_rationale,
            "temporal_explanation": c.temporal_explanation,
            "involved_document_ids": c.involved_document_ids or [],
            "confidence_score": c.confidence_score,
            "classification": c.classification,
            "created_at": c.created_at,
        }
        for c in conflicts
    ]


@router.get(
    "/review-queue",
    summary="Query normalization human review queue",
)
def list_review_queue_items(
    item_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(NormalizationReviewQueue)
    if item_type:
        query = query.filter(NormalizationReviewQueue.item_type == item_type)
    if status:
        query = query.filter(NormalizationReviewQueue.status == status)

    items = query.limit(limit).all()
    return [
        {
            "id": i.id,
            "item_type": i.item_type,
            "item_id": i.item_id,
            "reason": i.reason,
            "status": i.status,
            "assigned_to": i.assigned_to,
            "resolution_notes": i.resolution_notes,
            "created_at": i.created_at,
            "resolved_at": i.resolved_at,
        }
        for i in items
    ]


@router.get(
    "/records/{record_id}/provenance",
    response_model=List[ProvenanceLink],
    summary="Get provenance links for a record",
)
def get_record_provenance(
    record_id: str,
    target_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    prov_mgr = NormalizationService(db).prov_mgr
    return prov_mgr.get_provenance_links(record_id, target_type)
