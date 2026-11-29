from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.decisions import (
    DecisionManagementService,
    DecisionCreateDTO,
    DecisionUpdateDTO,
    DecisionTransitionRequestDTO,
    DecisionReviewRequestDTO,
    DecisionDetailResponseDTO,
    DecisionListItemDTO,
    DecisionDashboardMetricsDTO,
    DecisionHistoryItemDTO,
    DecisionEvidenceItemDTO,
    RelatedDecisionDTO,
    DecisionComparisonResponseDTO,
    DecisionNotFoundError,
    DecisionSecurityError,
    InvalidTransitionError,
)

router = APIRouter(prefix="/decisions", tags=["Decision Authority & Lifecycle - Feature 02"])


@router.get("", response_model=List[DecisionListItemDTO])
def list_decisions(
    project_id: Optional[str] = Query(None, description="Filter by project ID"),
    department: Optional[str] = Query(None, description="Filter by department"),
    status: Optional[str] = Query(None, description="Filter by decision lifecycle status"),
    authority_status: Optional[str] = Query(None, description="Filter by authority validation status"),
    q: Optional[str] = Query(None, description="Search query in decision title/text"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Lists organizational decisions with evidence status, lifecycle state, and authority verification."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return svc.list_decisions(
        project_id=project_id,
        department=department,
        status=status,
        authority_status=authority_status,
        search_query=q,
        caller_role=caller_role,
        skip=skip,
        limit=limit,
    )


@router.get("/metrics", response_model=DecisionDashboardMetricsDTO)
def get_decision_dashboard_metrics(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns organizational decision counts grouped by lifecycle status and review requirements."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return svc.get_dashboard_metrics(caller_role=caller_role)


@router.get("/compare", response_model=DecisionComparisonResponseDTO)
def compare_decisions(
    ids: List[str] = Query(..., description="Decision IDs to compare (at least 2 recommended)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Compares decisions, differences, events, authority status, and grounded source evidence.
    Applies current user authorization so restricted evidence/decisions are withheld.
    """
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one decision ID must be provided.")
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return svc.compare_decisions(decision_ids=ids, caller_role=caller_role)


@router.get("/{decision_id}", response_model=DecisionDetailResponseDTO)
def get_decision_detail(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves full decision profile, authority explanation, evidence links, and audit history."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        return svc.get_decision_detail(decision_id=decision_id, caller_role=caller_role)
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.post("", response_model=DecisionDetailResponseDTO, status_code=status.HTTP_201_CREATED)
def create_decision(
    payload: DecisionCreateDTO,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Registers a new decision candidate.
    Distinguishes proposals from approvals and validates approver authority.
    Proposals and recommendations cannot be registered as approved without verified authority.
    """
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub") or current_user.get("id")
    return svc.create_decision(
        payload=payload,
        caller_role=caller_role,
        caller_user_id=caller_user_id,
    )


@router.patch("/{decision_id}", response_model=DecisionDetailResponseDTO)
def update_decision(
    decision_id: str,
    payload: DecisionUpdateDTO,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Updates non-lifecycle attributes of a decision record (requires Reviewer/Executive/Admin)."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    if caller_role.upper() not in ["ADMIN", "EXECUTIVE", "REVIEWER"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges to update decision records.",
        )

    try:
        # Enforces authorization before reading/mutating target
        svc.get_decision_detail(decision_id, caller_role=caller_role)
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    # Approval fields (approver_id, approved_amount) cannot be mutated via PATCH; must use /transition or /review
    if payload.approver_id is not None or payload.approved_amount is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Approval fields (approver_id, approved_amount) cannot be set via PATCH. Use /transition or /review.",
        )

    from backend.app.models.normalization import CanonicalDecision
    rec = svc.db.query(CanonicalDecision).filter(CanonicalDecision.id == decision_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Decision not found")

    if payload.title is not None:
        rec.title = payload.title
    if payload.description is not None:
        rec.canonical_decision_text = payload.description
    if payload.category is not None:
        rec.category = payload.category
    if payload.project_id is not None:
        rec.project_id = payload.project_id
    if payload.department is not None:
        rec.department = payload.department
    if payload.decision_conditions is not None:
        rec.decision_conditions = payload.decision_conditions
    if payload.proposed_amount is not None:
        rec.proposed_amount = payload.proposed_amount
    if payload.currency is not None:
        rec.currency = payload.currency
    if payload.effective_date is not None:
        rec.effective_date = payload.effective_date

    svc.db.commit()
    return svc.get_decision_detail(decision_id, caller_role=caller_role)


@router.get("/{decision_id}/history", response_model=List[DecisionHistoryItemDTO])
def get_decision_history(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves immutable chronological audit history of state transitions for a decision."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        return svc.get_decision_history(decision_id=decision_id, caller_role=caller_role)
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/{decision_id}/evidence", response_model=List[DecisionEvidenceItemDTO])
def get_decision_evidence(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves supporting and classified evidence excerpts for a decision."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        return svc.get_decision_evidence(decision_id=decision_id, caller_role=caller_role)
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/{decision_id}/related", response_model=List[RelatedDecisionDTO])
def get_related_decisions(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves superseded, superseding, and same-project connected decisions."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    try:
        return svc.get_related_decisions(decision_id=decision_id, caller_role=caller_role)
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.post("/{decision_id}/transition", response_model=DecisionDetailResponseDTO)
def transition_decision(
    decision_id: str,
    payload: DecisionTransitionRequestDTO,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Executes a formal decision state transition.
    Enforces valid transition paths, validates approver authority for approvals,
    and logs an immutable audit event.
    """
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub") or current_user.get("id")
    try:
        return svc.transition_decision(
            decision_id=decision_id,
            payload=payload,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except InvalidTransitionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{decision_id}/review", response_model=DecisionDetailResponseDTO)
def review_decision(
    decision_id: str,
    payload: DecisionReviewRequestDTO,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Human Review workflow: Allows authorized operators to confirm, reject,
    mark authority unknown, or resolve contradictory evidence.
    """
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub") or current_user.get("id")
    try:
        return svc.review_decision(
            decision_id=decision_id,
            payload=payload,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )
    except DecisionNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except DecisionSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except InvalidTransitionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/projects/{project_id}/decisions", response_model=List[DecisionListItemDTO])
def get_project_decisions_alias(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns decisions associated with a specific project."""
    svc = DecisionManagementService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return svc.get_project_decisions(project_id=project_id, caller_role=caller_role)


@router.get("/{decision_id}/relationships")
def get_decision_relationships_endpoint(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns authorized evidence-backed graph relationships for a decision."""
    from backend.app.graph.graph_service import GraphManagementService
    from backend.app.api.deps import get_current_user_account
    user_acc = get_current_user_account(current_user=current_user, db=db)
    svc = GraphManagementService(db)
    return svc.get_entity_relationships(decision_id, user=user_acc)
