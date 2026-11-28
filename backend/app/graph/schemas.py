from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from backend.app.graph.enums import (
    RelationshipType,
    RelationshipVerificationStatus,
    IntegrityIssueCategory,
    IntegrityIssueSeverity,
    IntegrityIssueType,
)


class EvidenceReferenceDTO(BaseModel):
    id: str
    evidence_id: str
    source_document_id: str
    quoted_text: str
    source_location: Optional[str] = None
    is_direct_evidence: bool = True
    created_at: datetime


class ReviewAuditDTO(BaseModel):
    id: str
    relationship_id: str
    action: str
    actor_user_id: str
    actor_name: str
    previous_status: str
    new_status: str
    review_notes: Optional[str] = None
    created_at: datetime


class RelationshipDTO(BaseModel):
    id: str
    source_record_id: str
    source_node_type: str
    target_record_id: str
    target_node_type: str
    relationship_type: str
    confidence: float
    lifecycle_status: str
    verification_status: str
    organization_id: str = "org-acme-corp"
    source_document_id: Optional[str] = None
    source_document_version: int = 1
    exact_quote: Optional[str] = None
    source_location: Optional[str] = None
    evidence_classification: str = "INTERNAL"
    evidence_validation_status: str = "SUPPORTED"
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    recorded_at: datetime
    superseded_at: Optional[datetime] = None
    confidence_score: float = 0.8
    validation_reason: Optional[str] = None
    reviewed_by_user_id: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    dispute_reason: Optional[str] = None
    classification: str = "INTERNAL"
    is_restricted: bool = False
    creation_source: str = "AI_EXTRACTION"
    update_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    evidence_links: List[EvidenceReferenceDTO] = Field(default_factory=list)
    review_audits: List[ReviewAuditDTO] = Field(default_factory=list)


class GraphNodeDTO(BaseModel):
    id: str
    node_type: str
    canonical_identifier: str
    title: str
    description: Optional[str] = None
    classification: str = "INTERNAL"
    lifecycle_status: str = "ACTIVE"
    validation_status: str = "SUPPORTED"
    project_id: Optional[str] = None
    aliases: List[str] = Field(default_factory=list)
    attributes: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class GraphExploreResponse(BaseModel):
    nodes: List[GraphNodeDTO]
    relationships: List[RelationshipDTO]
    total_nodes: int
    total_relationships: int
    start_node_id: Optional[str] = None
    depth: int = 1


class PathHopDTO(BaseModel):
    source_node: GraphNodeDTO
    relationship: RelationshipDTO
    target_node: GraphNodeDTO
    hop_index: int
    evidence_summary: str


class GraphPathDTO(BaseModel):
    start_node_id: str
    end_node_id: str
    path_length: int
    hops: List[PathHopDTO]
    overall_confidence: float
    is_verified_path: bool


class GraphPathsResponse(BaseModel):
    paths: List[GraphPathDTO]
    total_paths_found: int
    search_depth: int


class ReviewActionRequest(BaseModel):
    notes: Optional[str] = None
    dispute_reason: Optional[str] = None


class RelationshipReviewQueueItem(BaseModel):
    relationship: RelationshipDTO
    source_node: Optional[GraphNodeDTO] = None
    target_node: Optional[GraphNodeDTO] = None
    flag_reason: str
    days_in_queue: int = 0


class IntegrityIssueDTO(BaseModel):
    id: str
    category: IntegrityIssueCategory
    severity: IntegrityIssueSeverity
    issue_type: IntegrityIssueType
    relationship_id: Optional[str] = None
    source_node_id: Optional[str] = None
    target_node_id: Optional[str] = None
    description: str
    suggested_remediation: str
    detected_at: datetime


class GraphIntegrityReportDTO(BaseModel):
    total_relationships: int
    verified_count: int
    inferred_count: int
    requires_review_count: int
    disputed_count: int
    rejected_count: int
    superseded_count: int
    missing_evidence_count: int
    orphaned_edges_count: int
    cycles_detected_count: int
    overall_integrity_score: float  # 0.0 to 100.0
    issues: List[IntegrityIssueDTO] = Field(default_factory=list)
    generated_at: datetime
