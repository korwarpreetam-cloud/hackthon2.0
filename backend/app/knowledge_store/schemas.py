from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    KnowledgeIngestionStatus,
    KnowledgeChangeType,
    GraphRelationshipType,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeEvidenceLinkDTO(BaseModel):
    id: str
    knowledge_record_id: str
    evidence_id: str
    source_document_id: str
    source_chunk_id: Optional[str] = None
    quoted_text: str
    exact_match: bool = True
    offset_validation_status: str = "EXACT_OFFSET_MATCH"
    verification_status: str
    created_at: datetime = Field(default_factory=utc_now)


class KnowledgeValidationLinkDTO(BaseModel):
    id: str
    knowledge_record_id: str
    validation_run_id: str
    validation_outcome: str
    confidence_score: float = 1.0
    explanation: str
    created_at: datetime = Field(default_factory=utc_now)


class KnowledgeVersionDTO(BaseModel):
    id: str
    knowledge_record_id: str
    version_number: int
    change_type: KnowledgeChangeType
    change_reason: str
    state_snapshot_json: Dict[str, Any] = Field(default_factory=dict)
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    recorded_at: datetime = Field(default_factory=utc_now)
    created_at: datetime = Field(default_factory=utc_now)


class KnowledgeEntityDTO(BaseModel):
    id: str
    knowledge_record_id: str
    canonical_entity_id: str
    entity_type: str
    canonical_name: str
    normalized_name: str
    aliases: List[str] = Field(default_factory=list)
    attributes_json: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeClaimDTO(BaseModel):
    id: str
    knowledge_record_id: str
    canonical_claim_id: str
    canonical_subject_id: Optional[str] = None
    normalized_predicate: str
    normalized_object: str
    normalized_value: Optional[str] = None
    normalized_unit: Optional[str] = None
    polarity: str = "POSITIVE"
    modality: str = "CERTAIN"
    claim_fingerprint: str


class KnowledgeDecisionDTO(BaseModel):
    id: str
    knowledge_record_id: str
    canonical_decision_id: str
    decision_action: str
    stated_status: str
    approval_status: str
    authority_status: str
    approver_canonical_id: Optional[str] = None
    decision_maker_ids: List[str] = Field(default_factory=list)
    superseded_by_id: Optional[str] = None
    reversed_by_id: Optional[str] = None
    cycle_detected: bool = False


class KnowledgeEventDTO(BaseModel):
    id: str
    knowledge_record_id: str
    canonical_event_id: str
    event_type: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    timezone: Optional[str] = None
    participant_ids: List[str] = Field(default_factory=list)


class KnowledgeRationaleDTO(BaseModel):
    id: str
    knowledge_record_id: str
    canonical_rationale_id: str
    rationale_type: str
    description: str
    related_decision_id: Optional[str] = None
    related_claim_id: Optional[str] = None


class KnowledgeRelationshipDTO(BaseModel):
    id: str
    source_record_id: str
    source_node_type: KnowledgeRecordType
    target_record_id: str
    target_node_type: KnowledgeRecordType
    relationship_type: str
    confidence: float = 1.0
    lifecycle_status: KnowledgeLifecycleStatus = KnowledgeLifecycleStatus.ACTIVE
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utc_now)


class KnowledgeRecordDTO(BaseModel):
    id: str
    record_type: KnowledgeRecordType
    canonical_identifier: str
    title: str
    description: str
    lifecycle_status: KnowledgeLifecycleStatus
    validation_status: KnowledgeValidationStatus
    confidence_score: float = 1.0
    source_document_id: str
    project_id: Optional[str] = None
    classification: str = "INTERNAL"
    is_quarantined: bool = False
    version_number: int = 1
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    recorded_at: datetime = Field(default_factory=utc_now)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    # Associated typed data
    entity_data: Optional[KnowledgeEntityDTO] = None
    claim_data: Optional[KnowledgeClaimDTO] = None
    decision_data: Optional[KnowledgeDecisionDTO] = None
    event_data: Optional[KnowledgeEventDTO] = None
    rationale_data: Optional[KnowledgeRationaleDTO] = None
    evidence_links: List[KnowledgeEvidenceLinkDTO] = Field(default_factory=list)
    validation_links: List[KnowledgeValidationLinkDTO] = Field(default_factory=list)


class KnowledgeTimelineEventDTO(BaseModel):
    timestamp: datetime
    record_id: str
    record_type: KnowledgeRecordType
    title: str
    event_description: str
    status: str
    source_document_id: str


class KnowledgeGraphNodeDTO(BaseModel):
    node_id: str
    node_type: KnowledgeRecordType
    canonical_identifier: str
    label: str
    lifecycle_status: KnowledgeLifecycleStatus
    validation_status: KnowledgeValidationStatus
    classification: str


class KnowledgeGraphEdgeDTO(BaseModel):
    relationship_id: str
    source_node_id: str
    target_node_id: str
    relationship_type: str
    confidence: float
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None


class KnowledgeGraphViewDTO(BaseModel):
    nodes: List[KnowledgeGraphNodeDTO] = Field(default_factory=list)
    edges: List[KnowledgeGraphEdgeDTO] = Field(default_factory=list)


class KnowledgeSearchQueryDTO(BaseModel):
    query_text: str
    record_type: Optional[KnowledgeRecordType] = None
    project_id: Optional[str] = None
    classification: Optional[str] = None
    lifecycle_status: Optional[KnowledgeLifecycleStatus] = None
    validation_status: Optional[KnowledgeValidationStatus] = None
    limit: int = 20
    offset: int = 0


class KnowledgeSearchResultDTO(BaseModel):
    total_results: int
    records: List[KnowledgeRecordDTO] = Field(default_factory=list)


class KnowledgeReconciliationReportDTO(BaseModel):
    run_id: str
    timestamp: datetime = Field(default_factory=utc_now)
    total_records_checked: int = 0
    duplicates_detected: int = 0
    orphans_detected: int = 0
    broken_provenance_detected: int = 0
    cycles_detected: int = 0
    is_consistent: bool = True
    details: List[str] = Field(default_factory=list)


class KnowledgeIngestionSummaryDTO(BaseModel):
    ingestion_run_id: str
    document_id: str
    status: KnowledgeIngestionStatus
    records_created: int = 0
    records_updated: int = 0
    records_unchanged: int = 0
    records_archived: int = 0
    versions_created: int = 0
    relationships_created: int = 0
    evidence_links_created: int = 0
    duration_seconds: float = 0.0


# ======================================================================
# MASTER OUTPUT CONTRACT FOR LAYER 7: DOWNSTREAM INTELLIGENCE SERVICES
# ======================================================================
class Layer6KnowledgeStoreOutput(BaseModel):
    """
    Standardized Unified Organizational Knowledge Store Output Contract
    emitted by Layer 6 for consumption by Layer 7 (Downstream Intelligence Services).
    """
    knowledge_ingestion_run_id: str
    document_id: str
    source_id: str
    title: str
    status: KnowledgeIngestionStatus
    records: List[KnowledgeRecordDTO] = Field(default_factory=list)
    relationships: List[KnowledgeRelationshipDTO] = Field(default_factory=list)
    graph_view: KnowledgeGraphViewDTO = Field(default_factory=KnowledgeGraphViewDTO)
    reconciliation_summary: Optional[KnowledgeReconciliationReportDTO] = None
    created_at: datetime = Field(default_factory=utc_now)
