from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.temporal.temporal_engine import TemporalQueryEngine
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService
from backend.app.temporal.temporal_validator import TemporalConsistencyValidator
from backend.app.temporal.schemas import (
    TemporalFactDTO,
    BitemporalQueryResponse,
    HistoricalComparisonResponse,
    EntityHistoricalStateDTO,
    TimelineEventDTO,
    TemporalValidationReportDTO,
    CreateTemporalFactRequest,
)
from backend.app.temporal.enums import TemporalComparisonMode
from backend.app.intelligence.temporal.historical_intelligence_service import (
    HistoricalIntelligenceService,
    HistoricalAnswerDTO,
)

router = APIRouter(prefix="/history", tags=["Temporal Knowledge & Historical Reconstruction - Feature 03"])


class AskHistoricalQueryRequest(BaseModel):
    query_text: str
    subject_entity_id: Optional[str] = None


@router.post("/ask", response_model=HistoricalAnswerDTO)
def ask_historical_question(
    ask_in: AskHistoricalQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Answers natural language historical questions with deterministic bitemporal retrieval,
    strict date interpretation, evidence citations, and reversal notices.
    """
    service = HistoricalIntelligenceService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    return service.answer_historical_query(
        query_text=ask_in.query_text,
        subject_entity_id=ask_in.subject_entity_id,
        caller_role=caller_role,
    )


class CorrectFactRequest(BaseModel):
    fact_id: str
    new_value: str
    correction_reason: str
    new_source_document_id: Optional[str] = None
    new_source_evidence_id: Optional[str] = None
    new_evidence_quote: Optional[str] = None


@router.get("", response_model=BitemporalQueryResponse)
def get_historical_facts(
    valid_at: Optional[datetime] = Query(None, description="Valid-time coordinate [valid_from, valid_to)"),
    known_at: Optional[datetime] = Query(None, description="Transaction-time coordinate [recorded_at, superseded_at)"),
    subject_entity_id: Optional[str] = Query(None, description="Entity or project ID"),
    subject_type: Optional[str] = Query(None, description="PROJECT, DECISION, EMPLOYEE, CLAIM, RELATIONSHIP"),
    predicate: Optional[str] = Query(None, description="Predicate name, e.g. status, approved_budget, owner"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Bitemporal query endpoint.
    Retrieves facts that were valid at `valid_at` and known to the system as of `known_at`.
    """
    engine = TemporalQueryEngine(db)
    caller_role = current_user.get("role", "EMPLOYEE")

    facts = engine.query_bitemporal(
        valid_at=valid_at,
        known_at=known_at,
        subject_entity_id=subject_entity_id,
        subject_type=subject_type,
        predicate=predicate,
        caller_role=caller_role,
        limit=limit,
        offset=offset,
    )

    fact_dtos = [TemporalFactDTO.model_validate(f) for f in facts]
    summary = f"Retrieved {len(fact_dtos)} bitemporal facts"
    if valid_at:
        summary += f" valid at {valid_at.isoformat()}"
    if known_at:
        summary += f" known at {known_at.isoformat()}"

    return BitemporalQueryResponse(
        query_valid_at=valid_at,
        query_known_at=known_at,
        total_count=len(fact_dtos),
        facts=fact_dtos,
        as_of_summary=summary,
    )


@router.get("/as-of", response_model=BitemporalQueryResponse)
def get_as_of_facts(
    valid_at: Optional[datetime] = Query(None),
    known_at: Optional[datetime] = Query(None),
    subject_entity_id: Optional[str] = Query(None),
    subject_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Convenience alias for /history with explicit valid_at and known_at parameters."""
    return get_historical_facts(
        valid_at=valid_at,
        known_at=known_at,
        subject_entity_id=subject_entity_id,
        subject_type=subject_type,
        predicate=None,
        limit=100,
        offset=0,
        db=db,
        current_user=current_user,
    )


@router.get("/compare", response_model=HistoricalComparisonResponse)
def compare_historical_dates(
    date_a: datetime = Query(..., description="Start date for comparison"),
    date_b: datetime = Query(..., description="End date for comparison"),
    mode: TemporalComparisonMode = Query(TemporalComparisonMode.VALID_TIME),
    known_at: Optional[datetime] = Query(None),
    subject_entity_id: Optional[str] = Query(None),
    subject_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Compares organizational state between date_a and date_b.
    Identifies additions, deletions, updates, retroactive adjustments, and citations.
    """
    engine = TemporalQueryEngine(db)
    caller_role = current_user.get("role", "EMPLOYEE")

    return engine.compare_dates(
        date_a=date_a,
        date_b=date_b,
        mode=mode,
        known_at=known_at,
        subject_entity_id=subject_entity_id,
        subject_type=subject_type,
        caller_role=caller_role,
    )


@router.get("/entities/{entity_id}", response_model=EntityHistoricalStateDTO)
def get_entity_historical_state(
    entity_id: str,
    valid_at: Optional[datetime] = Query(None),
    known_at: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Reconstructs the full historical attribute state of an entity (Project, Decision,
    Employee, Claim) at a specific valid-time and transaction-time coordinate.
    """
    service = HistoricalReconstructionService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    return service.reconstruct_entity_state(
        subject_entity_id=entity_id,
        valid_at=valid_at,
        known_at=known_at,
        caller_role=caller_role,
    )


@router.get("/entities/{entity_id}/changes", response_model=List[TimelineEventDTO])
def get_entity_changes_timeline(
    entity_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Returns a complete chronological timeline of events for an entity,
    distinguishing real-world Event Time from System Recording Time.
    """
    engine = TemporalQueryEngine(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    return engine.get_subject_timeline(subject_entity_id=entity_id, caller_role=caller_role)


@router.get("/validate", response_model=TemporalValidationReportDTO)
def validate_temporal_consistency(
    subject_entity_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Audits temporal consistency across facts: checks for overlapping intervals,
    invalid ranges, retroactive corrections, and out-of-order ingestions.
    """
    validator = TemporalConsistencyValidator(db)
    return validator.validate_facts_consistency(subject_entity_id=subject_entity_id)


@router.post("/facts", response_model=TemporalFactDTO, status_code=status.HTTP_201_CREATED)
def create_temporal_fact(
    fact_in: CreateTemporalFactRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Records a new temporal fact with automatic historical continuity preservation."""
    caller_role = current_user.get("role", "EMPLOYEE")
    if caller_role.upper() not in ["ADMIN", "EXECUTIVE", "REVIEWER", "SYSTEM", "SERVICE"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges to record authoritative temporal facts.",
        )
    service = HistoricalReconstructionService(db)
    caller_user = current_user.get("sub", "api_user")

    fact = service.record_temporal_fact(
        request=fact_in,
        created_by=caller_user,
        caller_role=caller_role,
    )
    return TemporalFactDTO.model_validate(fact)


@router.post("/correct", response_model=TemporalFactDTO)
def correct_fact_transactionally(
    corr_in: CorrectFactRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Performs an audited transactional correction: closes the old fact in transaction time
    and records the corrected value while preserving full historical provenance.
    """
    service = HistoricalReconstructionService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    caller_user = current_user.get("sub", "api_user")

    try:
        new_fact = service.correct_fact_transactionally(
            fact_id=corr_in.fact_id,
            new_value=corr_in.new_value,
            correction_reason=corr_in.correction_reason,
            caller_user_id=caller_user,
            caller_role=caller_role,
            new_source_document_id=corr_in.new_source_document_id,
            new_source_evidence_id=corr_in.new_source_evidence_id,
            new_evidence_quote=corr_in.new_evidence_quote,
        )
        return TemporalFactDTO.model_validate(new_fact)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/seed-demo")
def seed_demo_history(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Seeds the mandatory 5-step demonstration scenario (non-production demo mode or ADMIN)."""
    from backend.app.core.config import settings
    if settings.ENVIRONMENT.lower() == "production" or (
        not settings.LOCAL_DEMO_MODE and current_user.get("role", "").upper() != "ADMIN"
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo seeding is disabled.")
    service = HistoricalReconstructionService(db)
    return service.seed_demonstration_scenario()


# Entity-specific sub-routes as requested in Section 9
@router.get("/projects/{project_id}/history", response_model=EntityHistoricalStateDTO)
def get_project_history(
    project_id: str,
    valid_at: Optional[datetime] = Query(None),
    known_at: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns historical reconstruction for a specific project."""
    service = HistoricalReconstructionService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    return service.reconstruct_entity_state(
        subject_entity_id=project_id,
        valid_at=valid_at,
        known_at=known_at,
        caller_role=caller_role,
    )


@router.get("/decisions/{decision_id}/history", response_model=EntityHistoricalStateDTO)
def get_decision_history(
    decision_id: str,
    valid_at: Optional[datetime] = Query(None),
    known_at: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns historical reconstruction for a specific decision."""
    service = HistoricalReconstructionService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    return service.reconstruct_entity_state(
        subject_entity_id=decision_id,
        valid_at=valid_at,
        known_at=known_at,
        caller_role=caller_role,
    )


@router.get("/claims/{claim_id}/history", response_model=EntityHistoricalStateDTO)
def get_claim_history(
    claim_id: str,
    valid_at: Optional[datetime] = Query(None),
    known_at: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns historical reconstruction for a specific claim."""
    service = HistoricalReconstructionService(db)
    caller_role = current_user.get("role", "EMPLOYEE")
    return service.reconstruct_entity_state(
        subject_entity_id=claim_id,
        valid_at=valid_at,
        known_at=known_at,
        caller_role=caller_role,
    )
