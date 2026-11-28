import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.extraction.schemas import (
    DocumentExtractionOutput,
    ClaimItem,
    DecisionItem,
    EventItem,
    EntityMentionItem,
    RationaleItem,
    EvidenceItem,
    RelationshipCandidateItem,
)
from backend.app.models.extraction import (
    ExtractionRun,
    ExtractedClaim,
    ExtractedDecision,
    ExtractedEvent,
    ExtractedEntityMention,
    ExtractedRationale,
    EvidenceRecord,
    ExtractedRelationship,
)
from backend.app.extraction.extraction_service import extraction_service

router = APIRouter(prefix="/extraction", tags=["AI Extraction - Layer 3"])


class BatchExtractionRequest(BaseModel):
    document_ids: List[str] = Field(..., min_length=1, max_length=50)


class BatchExtractionResponse(BaseModel):
    total_processed: int
    successful: int
    failed: int
    results: List[DocumentExtractionOutput]
    errors: Dict[str, str] = Field(default_factory=dict)


class ExtractionRunResponse(BaseModel):
    id: str
    document_id: str
    status: str
    llm_provider: str
    llm_model: str
    prompt_version: str
    quality_metrics: Dict[str, Any]
    error_message: Optional[str] = None
    created_at: Any
    completed_at: Optional[Any] = None


@router.post(
    "/process/{document_id}",
    response_model=DocumentExtractionOutput,
    status_code=status.HTTP_200_OK,
    summary="Process document through Layer 3 AI Extraction pipeline",
)
def process_document_extraction(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    """
    Executes AI extraction across all chunks of a context-prepared document.
    Extracts claims, decisions, events, rationales, entities, and candidate relationships.
    Enforces RBAC and source grounding.
    """
    return extraction_service.process_document_extraction(
        db=db,
        document_id=document_id,
        caller_auth=auth,
    )


@router.post(
    "/batch",
    response_model=BatchExtractionResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch process multiple documents through Layer 3 AI Extraction",
)
def batch_process_extractions(
    req: BatchExtractionRequest,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    results = []
    errors = {}
    success_count = 0
    fail_count = 0

    for doc_id in req.document_ids:
        try:
            res = extraction_service.process_document_extraction(
                db=db,
                document_id=doc_id,
                caller_auth=auth,
            )
            results.append(res)
            success_count += 1
        except Exception as e:
            errors[doc_id] = str(e)
            fail_count += 1

    return BatchExtractionResponse(
        total_processed=len(req.document_ids),
        successful=success_count,
        failed=fail_count,
        results=results,
        errors=errors,
    )


@router.get(
    "/documents/{document_id}",
    response_model=DocumentExtractionOutput,
    summary="Retrieve latest complete Layer 3 extraction output for a document",
)
def get_document_extraction(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    return extraction_service.get_extraction_output(db=db, document_id=document_id, caller_auth=auth)


@router.get(
    "/status/{document_id}",
    summary="Get extraction status and latest run summary for a document",
)
def get_document_extraction_status(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    run = (
        db.query(ExtractionRun)
        .filter(ExtractionRun.document_id == document_id)
        .order_by(desc(ExtractionRun.created_at))
        .first()
    )
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No extraction run recorded for document '{document_id}'.",
        )
    return {
        "run_id": run.id,
        "document_id": run.document_id,
        "status": run.status,
        "llm_provider": run.llm_provider,
        "llm_model": run.llm_model,
        "prompt_version": run.prompt_version,
        "quality_metrics": run.quality_metrics,
        "error_message": run.error_message,
        "created_at": run.created_at,
        "completed_at": run.completed_at,
    }


@router.get(
    "/claims",
    response_model=List[ClaimItem],
    summary="Query extracted claims across documents",
)
def list_extracted_claims(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    claim_type: Optional[str] = Query(None, description="Filter by claim type"),
    polarity: Optional[str] = Query(None, description="Filter by polarity"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(ExtractedClaim)
    if document_id:
        query = query.filter(ExtractedClaim.document_id == document_id)
    if claim_type:
        query = query.filter(ExtractedClaim.claim_type == claim_type)
    if polarity:
        query = query.filter(ExtractedClaim.polarity == polarity)

    claims = query.order_by(desc(ExtractedClaim.created_at)).offset(offset).limit(limit).all()
    return [
        ClaimItem(
            claim_id=c.id,
            document_id=c.document_id,
            chunk_id=c.chunk_id,
            original_text=c.original_text,
            normalized_statement=c.normalized_statement,
            subject_text=c.subject_text,
            predicate=c.predicate,
            object_text=c.object_text,
            claim_type=c.claim_type,
            polarity=c.polarity,
            modality=c.modality,
            temporal_expression=c.temporal_expression,
            extracted_entities=c.extracted_entities or [],
            extraction_confidence=c.extraction_confidence,
            evidence_references=[EvidenceItem(**e) for e in (c.evidence_references or [])],
            extraction_method=c.extraction_method,
            extraction_model=c.extraction_model,
            prompt_version=c.prompt_version,
            created_at=c.created_at,
        )
        for c in claims
    ]


@router.get(
    "/decisions",
    response_model=List[DecisionItem],
    summary="Query extracted organizational decisions",
)
def list_extracted_decisions(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by decision status"),
    action: Optional[str] = Query(None, description="Filter by decision action"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(ExtractedDecision)
    if document_id:
        query = query.filter(ExtractedDecision.document_id == document_id)
    if status_filter:
        query = query.filter(ExtractedDecision.stated_status == status_filter)
    if action:
        query = query.filter(ExtractedDecision.decision_action == action)

    decisions = query.order_by(desc(ExtractedDecision.created_at)).offset(offset).limit(limit).all()
    return [
        DecisionItem(
            decision_record_id=d.id,
            document_id=d.document_id,
            chunk_id=d.chunk_id,
            decision_title=d.decision_title,
            decision_description=d.decision_description,
            decision_action=d.decision_action,
            decision_subject=d.decision_subject,
            previous_value=d.previous_value,
            proposed_value=d.proposed_value,
            resulting_value=d.resulting_value,
            stated_status=d.stated_status,
            mentioned_decision_makers=d.mentioned_decision_makers or [],
            mentioned_approvers=d.mentioned_approvers or [],
            rationale_references=d.rationale_references or [],
            related_event_ids=d.related_event_ids or [],
            evidence_references=[EvidenceItem(**e) for e in (d.evidence_references or [])],
            extraction_confidence=d.extraction_confidence,
            extraction_model=d.extraction_model,
            prompt_version=d.prompt_version,
            created_at=d.created_at,
        )
        for d in decisions
    ]


@router.get(
    "/events",
    response_model=List[EventItem],
    summary="Query extracted organizational events",
)
def list_extracted_events(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(ExtractedEvent)
    if document_id:
        query = query.filter(ExtractedEvent.document_id == document_id)
    if event_type:
        query = query.filter(ExtractedEvent.event_type == event_type)

    events = query.order_by(desc(ExtractedEvent.created_at)).offset(offset).limit(limit).all()
    return [
        EventItem(
            event_id=ev.id,
            document_id=ev.document_id,
            chunk_id=ev.chunk_id,
            event_type=ev.event_type,
            event_title=ev.event_title,
            event_description=ev.event_description,
            participants=ev.participants or [],
            project_references=ev.project_references or [],
            event_time=ev.event_time,
            event_time_expression=ev.event_time_expression,
            event_location=ev.event_location,
            event_status=ev.event_status,
            related_decision_ids=ev.related_decision_ids or [],
            evidence_references=[EvidenceItem(**e) for e in (ev.evidence_references or [])],
            extraction_confidence=ev.extraction_confidence,
            created_at=ev.created_at,
        )
        for ev in events
    ]


@router.get(
    "/entities",
    response_model=List[EntityMentionItem],
    summary="Query extracted entity mentions",
)
def list_extracted_entities(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(ExtractedEntityMention)
    if document_id:
        query = query.filter(ExtractedEntityMention.document_id == document_id)
    if entity_type:
        query = query.filter(ExtractedEntityMention.entity_type == entity_type)

    entities = query.order_by(desc(ExtractedEntityMention.created_at)).offset(offset).limit(limit).all()
    return [
        EntityMentionItem(
            entity_mention_id=ent.id,
            document_id=ent.document_id,
            chunk_id=ent.chunk_id,
            original_text=ent.original_text,
            entity_type=ent.entity_type,
            canonical_entity_id=ent.canonical_entity_id,
            canonical_entity_type=ent.canonical_entity_type,
            resolution_status=ent.resolution_status,
            mention_context=ent.mention_context,
            evidence_references=[EvidenceItem(**e) for e in (ent.evidence_references or [])],
            extraction_confidence=ent.extraction_confidence,
        )
        for ent in entities
    ]


@router.get(
    "/rationales",
    response_model=List[RationaleItem],
    summary="Query extracted decision rationales and drivers",
)
def list_extracted_rationales(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    rationale_type: Optional[str] = Query(None, description="Filter by rationale type"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(ExtractedRationale)
    if document_id:
        query = query.filter(ExtractedRationale.document_id == document_id)
    if rationale_type:
        query = query.filter(ExtractedRationale.rationale_type == rationale_type)

    rationales = query.order_by(desc(ExtractedRationale.created_at)).offset(offset).limit(limit).all()
    return [
        RationaleItem(
            rationale_id=r.id,
            document_id=r.document_id,
            chunk_id=r.chunk_id,
            related_decision_id=r.related_decision_id,
            rationale_text=r.rationale_text,
            rationale_type=r.rationale_type,
            supporting_statement=r.supporting_statement,
            mentioned_constraints=r.mentioned_constraints or [],
            mentioned_risks=r.mentioned_risks or [],
            mentioned_benefits=r.mentioned_benefits or [],
            evidence_references=[EvidenceItem(**e) for e in (r.evidence_references or [])],
            extraction_confidence=r.extraction_confidence,
        )
        for r in rationales
    ]


@router.get(
    "/relationships",
    response_model=List[RelationshipCandidateItem],
    summary="Query extracted candidate relationships",
)
def list_extracted_relationships(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(ExtractedRelationship)
    if document_id:
        query = query.filter(ExtractedRelationship.document_id == document_id)
    if relationship_type:
        query = query.filter(ExtractedRelationship.relationship_type == relationship_type)

    relationships = query.order_by(desc(ExtractedRelationship.created_at)).offset(offset).limit(limit).all()
    return [
        RelationshipCandidateItem(
            relationship_id=rel.id,
            source_record_id=rel.source_record_id,
            source_record_type=rel.source_record_type,
            target_record_id=rel.target_record_id,
            target_record_type=rel.target_record_type,
            relationship_type=rel.relationship_type,
            evidence_references=[EvidenceItem(**e) for e in (rel.evidence_references or [])],
            extraction_confidence=rel.extraction_confidence,
            resolution_status=rel.resolution_status,
            created_at=rel.created_at,
        )
        for rel in relationships
    ]


@router.get(
    "/evidence",
    response_model=List[EvidenceItem],
    summary="Query extracted evidence grounding records",
)
def list_evidence_records(
    document_id: Optional[str] = Query(None, description="Filter by document ID"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    query = db.query(EvidenceRecord)
    if document_id:
        query = query.filter(EvidenceRecord.document_id == document_id)

    records = query.order_by(desc(EvidenceRecord.created_at)).offset(offset).limit(limit).all()
    return [
        EvidenceItem(
            chunk_id=e.chunk_id,
            page_number=e.page_number,
            section_title=e.section_title,
            start_position=e.start_position,
            end_position=e.end_position,
            quoted_text=e.quoted_text,
            evidence_relation=e.evidence_relation,
        )
        for e in records
    ]


@router.get(
    "/runs/{run_id}",
    response_model=ExtractionRunResponse,
    summary="Retrieve details of a specific extraction run",
)
def get_extraction_run(
    run_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    run = db.query(ExtractionRun).filter(ExtractionRun.id == run_id).first()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Extraction run '{run_id}' not found.",
        )
    return ExtractionRunResponse(
        id=run.id,
        document_id=run.document_id,
        status=run.status,
        llm_provider=run.llm_provider,
        llm_model=run.llm_model,
        prompt_version=run.prompt_version,
        quality_metrics=run.quality_metrics or {},
        error_message=run.error_message,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.post(
    "/runs/{run_id}/retry",
    response_model=DocumentExtractionOutput,
    summary="Retry a failed or partial extraction run",
)
def retry_extraction_run(
    run_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    return extraction_service.retry_extraction(
        db=db,
        run_id=run_id,
        caller_auth=auth,
    )
