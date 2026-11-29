from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.intelligence.schemas import (
    IntelligenceQueryRequest,
    Layer7IntelligenceResponse,
    DecisionIntelligenceResponse,
    ProjectIntelligenceResponse,
    OrganizationalIntelligenceResponse,
    ImpactAnalysisResponse,
    KnowledgeDiscoveryResponse,
)
from backend.app.intelligence.intelligence_service import IntelligenceService
from backend.app.intelligence.exceptions import (
    IntelligenceError,
    InsufficientEvidenceError,
    IntelligenceSecurityError,
)
from backend.app.intelligence.search import (
    IntelligenceSearchService,
    IntelligenceSearchRequest,
    IntelligenceSearchResponse,
    SearchMode,
    SearchFilterOptionsDTO,
    SearchSuggestionsResponse,
    SavedSearchCreateDTO,
    SavedSearchDTO,
    SearchResultItemDTO,
)

router = APIRouter(prefix="/intelligence", tags=["Downstream Intelligence Services - Layer 7"])


@router.post("/query", response_model=Layer7IntelligenceResponse)
def execute_intelligence_query(
    request: IntelligenceQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Executes natural language intelligence queries across the Knowledge Store.
    Classifies intent, routes to specialized intelligence engines, enforces RBAC,
    and returns evidence-grounded answers with verifiable citations.
    """
    service = IntelligenceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub")

    try:
        return service.execute_query(
            request=request,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )
    except IntelligenceSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Intelligence query failed: {str(e)}")


@router.get("/decisions/{decision_id}", response_model=DecisionIntelligenceResponse)
def get_decision_intelligence(
    decision_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Retrieves in-depth decision intelligence: stated status, approval verification,
    approver policy authority, rationales, timeline, and downstream project impact.
    """
    service = IntelligenceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")

    try:
        return service.decision_service.analyze_decision(
            decision_id_or_canon=decision_id,
            caller_role=caller_role,
        )
    except InsufficientEvidenceError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except IntelligenceSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/projects/{project_id}", response_model=ProjectIntelligenceResponse)
def get_project_intelligence(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Retrieves evidence-grounded project profile: status, ownership, responsible teams,
    decisions, milestones, risks, and dependencies.
    """
    service = IntelligenceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")

    try:
        return service.project_service.analyze_project(
            project_id_or_code=project_id,
            caller_role=caller_role,
            current_user=current_user,
        )
    except InsufficientEvidenceError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except IntelligenceSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/organization/entities/{entity_id}", response_model=OrganizationalIntelligenceResponse)
def get_organizational_entity_intelligence(
    entity_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Retrieves organizational intelligence for an employee or team without
    conflating document uploaders or authors with authoritative owners.
    """
    service = IntelligenceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")

    try:
        return service.org_service.analyze_entity(
            entity_id_or_name=entity_id,
            caller_role=caller_role,
        )
    except InsufficientEvidenceError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/impact/analyze", response_model=ImpactAnalysisResponse)
def analyze_impact(
    root_identifier: str = Query(..., description="Root record ID or canonical identifier"),
    max_depth: int = Query(2, ge=1, le=5),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Performs bounded knowledge graph traversal to analyze downstream
    direct, indirect, and dependency impacts with explainable paths.
    """
    service = IntelligenceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")

    try:
        return service.impact_service.analyze_impact(
            root_identifier=root_identifier,
            max_depth=max_depth,
            caller_role=caller_role,
        )
    except InsufficientEvidenceError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except IntelligenceSecurityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/discover", response_model=KnowledgeDiscoveryResponse)
def discover_knowledge_insights(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Identifies hidden connections, knowledge gaps, unverified approvals,
    and contradictory policies across the Unified Knowledge Store.
    """
    service = IntelligenceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return service.discovery_service.discover_insights(caller_role=caller_role)


# -------------------------------------------------------------
# Feature 01: Intelligence Search Endpoints
# -------------------------------------------------------------

@router.post("/search", response_model=IntelligenceSearchResponse)
def execute_intelligence_search(
    request: IntelligenceSearchRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Central Organizational Discovery & Search Engine:
    Searches across documents, claims, decisions, employees, projects,
    and knowledge records with evidence provenance, contradiction detection,
    bitemporal historical filters, and strict RBAC authorization.
    """
    search_svc = IntelligenceSearchService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub") or current_user.get("id")

    return search_svc.search(
        request=request,
        caller_role=caller_role,
        caller_user_id=caller_user_id,
    )


@router.get("/search/filters", response_model=SearchFilterOptionsDTO)
def get_search_filter_options(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns available projects, departments, record types, and statuses for search filtering."""
    search_svc = IntelligenceSearchService(db)
    return search_svc.get_filter_options()


@router.get("/search/suggestions", response_model=SearchSuggestionsResponse)
def get_search_suggestions(
    q: str = Query(..., min_length=1, max_length=200),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Returns search completion suggestions and recommended search mode for a query prefix."""
    search_svc = IntelligenceSearchService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return search_svc.get_suggestions(query=q, caller_role=caller_role)


@router.post("/search/saved", response_model=SavedSearchDTO, status_code=status.HTTP_201_CREATED)
def create_saved_search(
    payload: SavedSearchCreateDTO,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Saves a search query and filter configuration for the authenticated user."""
    search_svc = IntelligenceSearchService(db)
    caller_user_id = current_user.get("sub") or current_user.get("id") or "anonymous_user"
    return search_svc.create_saved_search(payload=payload, owner_user_id=caller_user_id)


@router.get("/search/saved", response_model=List[SavedSearchDTO])
def list_saved_searches(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Lists saved searches owned by the user or shared organization-wide."""
    search_svc = IntelligenceSearchService(db)
    caller_user_id = current_user.get("sub") or current_user.get("id") or "anonymous_user"
    return search_svc.list_saved_searches(user_id=caller_user_id)


@router.get("/search/saved/{saved_id}", response_model=SavedSearchDTO)
def get_saved_search(
    saved_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves a specific saved search with permission checks."""
    search_svc = IntelligenceSearchService(db)
    caller_user_id = current_user.get("sub") or current_user.get("id") or "anonymous_user"
    item = search_svc.get_saved_search(saved_id=saved_id, user_id=caller_user_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved search not found or unauthorized")
    return item


@router.delete("/search/saved/{saved_id}")
def delete_saved_search(
    saved_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Deletes a saved search owned by the authenticated user."""
    search_svc = IntelligenceSearchService(db)
    caller_user_id = current_user.get("sub") or current_user.get("id") or "anonymous_user"
    deleted = search_svc.delete_saved_search(saved_id=saved_id, user_id=caller_user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved search not found or unauthorized to delete")
    return {"status": "SUCCESS", "deleted_id": saved_id}


@router.get("/search/results/{result_id}", response_model=SearchResultItemDTO)
def get_search_result_details(
    result_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves full details, evidence citations, and context for an individual search result item."""
    search_svc = IntelligenceSearchService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub") or current_user.get("id")

    item = search_svc.get_result_by_id(
        result_id=result_id,
        caller_role=caller_role,
        caller_user_id=caller_user_id,
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Search result item '{result_id}' not found or access denied")
    return item


app_health = {
    "status": "healthy",
    "layer": "Layer 7: Downstream Intelligence Services",
    "version": "7.0.0",
}


@router.get("/health")
def intelligence_health():
    """Returns Layer 7 health and service availability."""
    return app_health
