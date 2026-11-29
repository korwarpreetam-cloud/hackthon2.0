from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from backend.app.intelligence.enums import (
    QueryIntent,
    UncertaintyStatus,
    ImpactCategory,
    DiscoveryCategory,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CitationDTO(BaseModel):
    record_id: str
    source_document_id: str
    source_chunk_id: Optional[str] = None
    quoted_text: str
    exact_match: bool = True
    verification_status: str
    validation_status: str


class QueryPlanDTO(BaseModel):
    intent: QueryIntent
    entities_mentioned: List[str] = Field(default_factory=list)
    project_references: List[str] = Field(default_factory=list)
    temporal_scope: Optional[Dict[str, Any]] = None
    required_record_types: List[KnowledgeRecordType] = Field(default_factory=list)
    graph_depth_needed: int = 1
    requires_historical: bool = False


class DecisionTimelineItemDTO(BaseModel):
    timestamp: datetime
    title: str
    status: str
    change_type: str
    description: str


class DecisionIntelligenceResponse(BaseModel):
    decision_id: str
    canonical_decision_id: str
    title: str
    stated_status: str
    approval_status: str
    authority_status: str
    approver_canonical_id: Optional[str] = None
    is_authority_verified: bool = False
    rationales: List[str] = Field(default_factory=list)
    alternatives_considered: List[str] = Field(default_factory=list)
    timeline: List[DecisionTimelineItemDTO] = Field(default_factory=list)
    affected_projects: List[str] = Field(default_factory=list)
    evidence_citations: List[CitationDTO] = Field(default_factory=list)
    unresolved_questions: List[str] = Field(default_factory=list)


class ProjectIntelligenceResponse(BaseModel):
    project_id: str
    project_code: str
    canonical_name: str
    status: str
    ownership: Dict[str, Any] = Field(default_factory=dict)
    responsible_teams: List[str] = Field(default_factory=list)
    decisions: List[str] = Field(default_factory=list)
    events: List[str] = Field(default_factory=list)
    milestones: List[Any] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    flagged_risks: List[Dict[str, Any]] = Field(default_factory=list)
    active_decisions: List[Dict[str, Any]] = Field(default_factory=list)
    dependencies: List[str] = Field(default_factory=list)
    recent_changes: List[str] = Field(default_factory=list)
    evidence_citations: List[CitationDTO] = Field(default_factory=list)


class OrganizationalIntelligenceResponse(BaseModel):
    entity_id: str
    entity_type: str
    canonical_name: str
    current_role_or_dept: Optional[str] = None
    ownerships: List[str] = Field(default_factory=list)
    responsibilities_history: List[str] = Field(default_factory=list)
    teams: List[str] = Field(default_factory=list)
    cross_team_dependencies: List[str] = Field(default_factory=list)
    evidence_citations: List[CitationDTO] = Field(default_factory=list)


class ImpactItemDTO(BaseModel):
    affected_record_id: str
    affected_record_title: str
    affected_record_type: KnowledgeRecordType
    impact_category: ImpactCategory
    relationship_path: List[str] = Field(default_factory=list)
    confidence: float = 1.0
    explanation: str


class ImpactAnalysisResponse(BaseModel):
    root_entity_id: str
    root_entity_title: str
    impact_summary: str
    impact_items: List[ImpactItemDTO] = Field(default_factory=list)
    evidence_citations: List[CitationDTO] = Field(default_factory=list)


class DiscoveryItemDTO(BaseModel):
    category: DiscoveryCategory
    title: str
    description: str
    related_record_ids: List[str] = Field(default_factory=list)
    confidence: float = 1.0
    suggested_action: str


class KnowledgeDiscoveryResponse(BaseModel):
    discovery_items: List[DiscoveryItemDTO] = Field(default_factory=list)
    total_discoveries: int = 0


class EvaluationMetricsDTO(BaseModel):
    precision: float = 1.0
    citation_accuracy: float = 1.0
    hallucination_score: float = 0.0
    latency_seconds: float = 0.0
    tokens_used: int = 0


class IntelligenceQueryRequest(BaseModel):
    query_text: str
    project_id: Optional[str] = None
    target_record_id: Optional[str] = None
    as_of_date: Optional[datetime] = None
    include_graph_context: bool = True
    max_citations: int = 10


# ======================================================================
# MASTER RESPONSE CONTRACT FOR LAYER 7: DOWNSTREAM INTELLIGENCE SERVICES
# ======================================================================
class Layer7IntelligenceResponse(BaseModel):
    """
    Standardized Downstream Intelligence Response emitted by Layer 7
    for Product Experiences (Layer 8) and API consumers.
    """
    query_id: str
    original_query: str
    interpreted_intent: QueryIntent
    answer: str
    structured_results: Dict[str, Any] = Field(default_factory=dict)
    knowledge_record_ids: List[str] = Field(default_factory=list)
    evidence_citations: List[CitationDTO] = Field(default_factory=list)
    validation_context: Dict[str, Any] = Field(default_factory=dict)
    temporal_context: Optional[Dict[str, Any]] = None
    uncertainty_status: UncertaintyStatus = UncertaintyStatus.CONFIDENTLY_SUPPORTED
    unresolved_questions: List[str] = Field(default_factory=list)
    services_invoked: List[str] = Field(default_factory=list)
    retrieval_metadata: Dict[str, Any] = Field(default_factory=dict)
    model_metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=utc_now)
