from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db, get_current_user_account
from backend.app.models.security import UserAccount
from backend.app.security.enums import Permission
from backend.app.graph.schemas import (
    GraphNodeDTO,
    RelationshipDTO,
    GraphExploreResponse,
    GraphPathsResponse,
    GraphIntegrityReportDTO,
    RelationshipReviewQueueItem,
    EvidenceReferenceDTO,
    ReviewActionRequest,
)
from backend.app.graph.graph_service import GraphManagementService

router = APIRouter(prefix="/graph", tags=["Knowledge Graph Integrity - Feature 05"])


@router.get("/explore", response_model=GraphExploreResponse)
def explore_graph(
    node_id: Optional[str] = Query(None, description="Starting node ID to explore"),
    depth: int = Query(2, ge=1, le=5, description="Traversal depth"),
    relationship_type: Optional[str] = Query(None, description="Filter by relationship type"),
    verification_status: Optional[str] = Query(None, description="Filter by verification status"),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Explores knowledge graph outwards from `node_id` with bounded depth and cycle prevention.
    Filters inaccessible nodes and relationships based on caller clearance and organization.
    """
    svc = GraphManagementService(db)
    return svc.explore(
        start_node_id=node_id,
        user=user,
        depth=depth,
        rel_type_filter=relationship_type,
        status_filter=verification_status,
    )


@router.get("/paths", response_model=GraphPathsResponse)
def find_graph_paths(
    start_node_id: str = Query(..., description="Start node ID"),
    end_node_id: str = Query(..., description="Destination node ID"),
    max_depth: int = Query(4, ge=1, le=5, description="Maximum path length"),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Finds bounded evidence-backed paths between two nodes with hop-by-hop explanations.
    """
    svc = GraphManagementService(db)
    return svc.find_paths(
        start_node_id=start_node_id,
        end_node_id=end_node_id,
        user=user,
        max_depth=max_depth,
    )


@router.get("/integrity", response_model=GraphIntegrityReportDTO)
def get_graph_integrity_report(
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Evaluates knowledge graph structural, evidence, semantic, temporal and security integrity.
    """
    svc = GraphManagementService(db)
    org_id = user.organization_id if user else "org-acme-corp"
    return svc.get_integrity_report(organization_id=org_id)


@router.get("/review-queue", response_model=List[RelationshipReviewQueueItem])
def get_review_queue(
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Retrieves candidate, disputed, or review-flagged relationships for authorized human reviewers.
    """
    svc = GraphManagementService(db)
    org_id = user.organization_id if user else "org-acme-corp"
    return svc.get_review_queue(organization_id=org_id)


@router.get("/entities/{entity_id}", response_model=GraphNodeDTO)
def get_entity_node(
    entity_id: str,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Retrieves graph node details for a specific entity or knowledge record.
    """
    from backend.app.models.knowledge_store import KnowledgeRecord
    rec = db.query(KnowledgeRecord).filter(KnowledgeRecord.id == entity_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Entity node not found")
    svc = GraphManagementService(db)
    return svc.traversal_svc._convert_node(rec)


@router.get("/entities/{entity_id}/relationships", response_model=List[RelationshipDTO])
def get_entity_relationships(
    entity_id: str,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Returns all incoming and outgoing evidence-backed relationships for an entity.
    """
    svc = GraphManagementService(db)
    return svc.get_entity_relationships(entity_id)


@router.get("/relationships/{relationship_id}", response_model=RelationshipDTO)
def get_relationship_detail(
    relationship_id: str,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Retrieves full details of a relationship including exact quote, validity, and review history.
    """
    svc = GraphManagementService(db)
    rel = svc.get_relationship_by_id(relationship_id)
    if not rel:
        raise HTTPException(status_code=404, detail="Relationship not found")
    return rel


@router.get("/relationships/{relationship_id}/evidence", response_model=List[EvidenceReferenceDTO])
def get_relationship_evidence(
    relationship_id: str,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Returns supporting evidence references for a given relationship.
    """
    svc = GraphManagementService(db)
    rel = svc.get_relationship_by_id(relationship_id)
    if not rel:
        raise HTTPException(status_code=404, detail="Relationship not found")
    return rel.evidence_links


@router.post("/relationships/{relationship_id}/verify", response_model=RelationshipDTO)
def verify_relationship(
    relationship_id: str,
    req: ReviewActionRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Transitions relationship to VERIFIED with audit logging.
    """
    svc = GraphManagementService(db)
    try:
        return svc.verify_relationship(relationship_id=relationship_id, actor=user, notes=req.notes)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/relationships/{relationship_id}/reject", response_model=RelationshipDTO)
def reject_relationship(
    relationship_id: str,
    req: ReviewActionRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Transitions relationship to REJECTED with audit logging.
    """
    svc = GraphManagementService(db)
    try:
        return svc.reject_relationship(relationship_id=relationship_id, actor=user, notes=req.notes)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/relationships/{relationship_id}/dispute", response_model=RelationshipDTO)
def dispute_relationship(
    relationship_id: str,
    req: ReviewActionRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Flags relationship as DISPUTED with reason and audit logging.
    """
    if not req.dispute_reason:
        raise HTTPException(status_code=400, detail="dispute_reason is required")
    svc = GraphManagementService(db)
    try:
        return svc.dispute_relationship(
            relationship_id=relationship_id,
            actor=user,
            dispute_reason=req.dispute_reason,
            notes=req.notes,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/projects/{project_id}/relationships", response_model=List[RelationshipDTO])
def get_project_relationships(
    project_id: str,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Returns all evidence-backed graph relationships for a given project.
    """
    svc = GraphManagementService(db)
    return svc.get_entity_relationships(project_id)


@router.get("/decisions/{decision_id}/relationships", response_model=List[RelationshipDTO])
def get_decision_relationships(
    decision_id: str,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Returns all evidence-backed graph relationships for a given decision.
    """
    svc = GraphManagementService(db)
    return svc.get_entity_relationships(decision_id)


@router.post("/seed-demo")
def seed_graph_demo_scenario(
    db: Session = Depends(get_db),
    user: UserAccount = Depends(get_current_user_account),
):
    """
    Seeds Section 19 Demonstration Scenario (Project Alpha, Alex, Priya, Project Beta, Budget & Revocation).
    """
    svc = GraphManagementService(db)
    org_id = user.organization_id if user else "org-acme-corp"
    return svc.seed_demo_scenario(organization_id=org_id)
