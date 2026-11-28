import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.validation.schemas import (
    Layer5ValidatedKnowledgeOutput,
    EvidenceVerificationRecord,
    ValidatedClaimRecord,
    ValidatedDecisionRecord,
    ValidatedEventRecord,
    ContradictionAssessmentRecord,
    HumanReviewTaskRecord,
)
from backend.app.models.validation import (
    ValidationRun,
    EvidenceVerification,
    ValidatedClaim,
    ValidatedDecision,
    ValidatedEvent,
    ContradictionAssessment,
    HumanReviewTask,
)
from backend.app.validation.validation_service import ValidationService
from backend.app.validation.exceptions import (
    ValidationError,
    PermissionDeniedError,
)

router = APIRouter(prefix="/validation", tags=["Claim and Evidence Validation - Layer 5"])


class BatchValidationRequest(BaseModel):
    document_ids: List[str] = Field(..., min_length=1, max_length=50)


class BatchValidationResponse(BaseModel):
    total_processed: int
    successful: int
    failed: int
    results: List[Layer5ValidatedKnowledgeOutput]
    errors: Dict[str, str] = Field(default_factory=dict)


class ValidationRunResponse(BaseModel):
    id: str
    document_id: str
    status: str
    quality_metrics: Dict[str, Any]
    confidence_summary: Dict[str, Any]
    error_message: Optional[str] = None
    created_at: Any
    completed_at: Optional[Any] = None


class AssignReviewTaskRequest(BaseModel):
    reviewer_id: str


class ResolveReviewTaskRequest(BaseModel):
    resolution_decision: str
    comments: Optional[str] = None


@router.post(
    "/process/{document_id}",
    response_model=Layer5ValidatedKnowledgeOutput,
    status_code=status.HTTP_200_OK,
    summary="Validate claims and evidence for a document",
)
def process_document_validation(
    document_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    try:
        return service.process_validation(document_id=document_id, caller_auth=user)
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValidationError as e:
        if "not found" in str(e).lower():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post(
    "/batch",
    response_model=BatchValidationResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch validate multiple documents",
)
def batch_validate_documents(
    payload: BatchValidationRequest,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    results = []
    errors = {}

    for doc_id in payload.document_ids:
        try:
            res = service.process_validation(document_id=doc_id, caller_auth=user)
            results.append(res)
        except Exception as e:
            errors[doc_id] = str(e)

    return BatchValidationResponse(
        total_processed=len(payload.document_ids),
        successful=len(results),
        failed=len(errors),
        results=results,
        errors=errors,
    )


@router.get(
    "/documents/{document_id}",
    response_model=Layer5ValidatedKnowledgeOutput,
    summary="Get latest validation output for a document",
)
def get_document_validation_output(
    document_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    try:
        service.check_permissions(document_id=document_id, caller_auth=user)
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    return service.process_validation(document_id=document_id, caller_auth=user)


@router.get(
    "/status/{document_id}",
    response_model=ValidationRunResponse,
    summary="Get latest validation status for a document",
)
def get_document_validation_status(
    document_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    try:
        service.check_permissions(document_id=document_id, caller_auth=user)
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    run = (
        db.query(ValidationRun)
        .filter(ValidationRun.document_id == document_id)
        .order_by(desc(ValidationRun.created_at))
        .first()
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No validation run found")

    return ValidationRunResponse(
        id=run.id,
        document_id=run.document_id,
        status=run.status,
        quality_metrics=run.quality_metrics or {},
        confidence_summary=run.confidence_summary or {},
        error_message=run.error_message,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.get(
    "/runs/{run_id}",
    response_model=ValidationRunResponse,
    summary="Get validation run by ID",
)
def get_validation_run(
    run_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    run = db.query(ValidationRun).filter(ValidationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    service = ValidationService(db)
    try:
        service.check_permissions(document_id=run.document_id, caller_auth=user)
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    return ValidationRunResponse(
        id=run.id,
        document_id=run.document_id,
        status=run.status,
        quality_metrics=run.quality_metrics or {},
        confidence_summary=run.confidence_summary or {},
        error_message=run.error_message,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.post(
    "/runs/{run_id}/retry",
    response_model=Layer5ValidatedKnowledgeOutput,
    summary="Retry a failed validation run",
)
def retry_validation_run(
    run_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    run = db.query(ValidationRun).filter(ValidationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    service = ValidationService(db)
    try:
        return service.process_validation(document_id=run.document_id, caller_auth=user)
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get(
    "/claims",
    summary="Query validated claims",
)
def list_validated_claims(
    validation_outcome: Optional[str] = Query(None),
    temporal_status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(ValidatedClaim)
    if validation_outcome:
        query = query.filter(ValidatedClaim.validation_outcome == validation_outcome)
    if temporal_status:
        query = query.filter(ValidatedClaim.temporal_status == temporal_status)

    claims = query.limit(limit).all()
    return [
        {
            "id": c.id,
            "normalized_claim_id": c.normalized_claim_id,
            "canonical_claim_text": c.canonical_claim_text,
            "validation_outcome": c.validation_outcome,
            "temporal_status": c.temporal_status,
            "confidence_score": c.confidence_score,
            "supporting_evidence_ids": c.supporting_evidence_ids or [],
            "contradicting_evidence_ids": c.contradicting_evidence_ids or [],
            "explanation": c.explanation,
            "created_at": c.created_at,
        }
        for c in claims
    ]


@router.get(
    "/decisions",
    summary="Query validated decisions",
)
def list_validated_decisions(
    approval_status: Optional[str] = Query(None),
    authority_status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(ValidatedDecision)
    if approval_status:
        query = query.filter(ValidatedDecision.approval_status == approval_status)
    if authority_status:
        query = query.filter(ValidatedDecision.authority_status == authority_status)

    decisions = query.limit(limit).all()
    return [
        {
            "id": d.id,
            "canonical_decision_id": d.canonical_decision_id,
            "decision_title": d.decision_title,
            "stated_status": d.stated_status,
            "approval_status": d.approval_status,
            "authority_status": d.authority_status,
            "approver_id": d.approver_canonical_id,
            "cycle_detected": d.cycle_detected,
            "explanation": d.explanation,
            "created_at": d.created_at,
        }
        for d in decisions
    ]


@router.get(
    "/evidence",
    summary="Query evidence verification records",
)
def list_evidence_verifications(
    verification_status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(EvidenceVerification)
    if verification_status:
        query = query.filter(EvidenceVerification.verification_status == verification_status)

    records = query.limit(limit).all()
    return [
        {
            "id": e.id,
            "evidence_id": e.evidence_id,
            "source_document_id": e.source_document_id,
            "source_chunk_id": e.source_chunk_id,
            "quoted_text": e.quoted_text,
            "verification_status": e.verification_status,
            "exact_match": e.exact_match,
            "offset_validation_status": e.offset_validation_status,
            "source_integrity_status": e.source_integrity_status,
            "validation_reason": e.validation_reason,
            "verified_at": e.verified_at,
        }
        for e in records
    ]


@router.get(
    "/conflicts",
    summary="Query contradiction assessments",
)
def list_contradiction_assessments(
    outcome: Optional[str] = Query(None),
    is_genuine_contradiction: Optional[bool] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(ContradictionAssessment)
    if outcome:
        query = query.filter(ContradictionAssessment.outcome == outcome)
    if is_genuine_contradiction is not None:
        query = query.filter(ContradictionAssessment.is_genuine_contradiction == is_genuine_contradiction)

    records = query.limit(limit).all()
    return [
        {
            "id": c.id,
            "conflict_candidate_id": c.conflict_candidate_id,
            "conflict_category": c.conflict_category,
            "primary_record_id": c.primary_record_id,
            "conflicting_record_id": c.conflicting_record_id,
            "outcome": c.outcome,
            "is_genuine_contradiction": c.is_genuine_contradiction,
            "explanation": c.explanation,
            "created_at": c.created_at,
        }
        for c in records
    ]


@router.get(
    "/review-queue",
    summary="Query human review queue tasks",
)
def list_human_review_tasks(
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    query = db.query(HumanReviewTask)
    if status:
        query = query.filter(HumanReviewTask.status == status)
    if priority:
        query = query.filter(HumanReviewTask.priority == priority)

    tasks = query.limit(limit).all()
    return [
        {
            "id": t.id,
            "target_record_id": t.target_record_id,
            "target_record_type": t.target_record_type,
            "reason": t.reason,
            "priority": t.priority,
            "status": t.status,
            "assigned_to": t.assigned_to,
            "reviewer_comments": t.reviewer_comments,
            "resolution_decision": t.resolution_decision,
            "created_at": t.created_at,
            "resolved_at": t.resolved_at,
        }
        for t in tasks
    ]


@router.post(
    "/review/{review_id}/assign",
    summary="Assign a human review task",
)
def assign_review_task(
    review_id: str,
    payload: AssignReviewTaskRequest,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    task = service.review_service.assign_task(review_id, payload.reviewer_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review task not found")
    return {"status": "ASSIGNED", "task_id": task.id, "assigned_to": task.assigned_to}


@router.post(
    "/review/{review_id}/resolve",
    summary="Resolve a human review task",
)
def resolve_review_task(
    review_id: str,
    payload: ResolveReviewTaskRequest,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    task = service.review_service.resolve_task(
        review_id, payload.resolution_decision, payload.comments
    )
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review task not found")
    return {"status": "RESOLVED", "task_id": task.id, "resolution": task.resolution_decision}


@router.get(
    "/records/{record_id}/explanation",
    summary="Get explainability report for a validated record",
)
def get_record_explanation(
    record_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, Any] = Depends(get_current_user_or_dev),
):
    service = ValidationService(db)
    return service.audit_service.get_record_explanation(record_id)
