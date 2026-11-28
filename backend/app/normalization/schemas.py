from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from backend.app.extraction.enums import (
    ClaimType,
    Polarity,
    Modality,
    EntityType,
    DecisionStatus,
    DecisionAction,
)
from backend.app.normalization.enums import (
    EntityResolutionStatus,
    EntityResolutionMethod,
    ClaimNormalizationStatus,
    DecisionResolutionStatus,
    EventResolutionStatus,
    ConflictCategory,
    ConflictStatus,
    NormalizedRelationshipStatus,
    NormalizationRunStatus,
)


class ProvenanceLink(BaseModel):
    document_id: str
    document_version_id: Optional[str] = None
    chunk_id: Optional[str] = None
    source_record_id: str
    source_record_type: str  # CLAIM, DECISION, EVENT, ENTITY, RATIONALE, RELATIONSHIP
    evidence_id: Optional[str] = None
    quoted_text: str
    start_position: Optional[int] = None
    end_position: Optional[int] = None
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    extraction_run_id: Optional[str] = None
    normalization_run_id: Optional[str] = None


class CanonicalEntityRecord(BaseModel):
    canonical_entity_id: str
    entity_type: EntityType = EntityType.ORGANIZATION
    canonical_name: str
    normalized_name: str
    aliases: List[str] = Field(default_factory=list)
    entity_fingerprint: str
    resolution_status: EntityResolutionStatus = EntityResolutionStatus.EXACT_MATCH
    resolution_method: EntityResolutionMethod = EntityResolutionMethod.EXACT_NAME_MATCH
    confidence: float = 1.0
    mention_ids: List[str] = Field(default_factory=list)
    provenance: List[ProvenanceLink] = Field(default_factory=list)
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class EntityResolutionOutput(BaseModel):
    source_mention_id: str
    canonical_entity_id: Optional[str] = None
    entity_type: EntityType = EntityType.ORGANIZATION
    original_name: str
    normalized_name: str
    matched_alias: Optional[str] = None
    resolution_status: EntityResolutionStatus = EntityResolutionStatus.UNRESOLVED
    resolution_method: EntityResolutionMethod = EntityResolutionMethod.UNRESOLVED
    confidence: float = 0.5
    ambiguity_reason: Optional[str] = None
    provenance: List[ProvenanceLink] = Field(default_factory=list)


class NormalizedClaimRecord(BaseModel):
    normalized_claim_id: str
    canonical_subject_id: Optional[str] = None
    canonical_subject_name: Optional[str] = None
    normalized_predicate: str
    normalized_object: str
    normalized_value: Optional[str] = None
    normalized_unit: Optional[str] = None
    normalized_time: Optional[str] = None
    polarity: Polarity = Polarity.POSITIVE
    modality: Modality = Modality.CERTAIN
    claim_type: ClaimType = ClaimType.FACTUAL
    claim_fingerprint: str
    source_claim_ids: List[str] = Field(default_factory=list)
    original_statements: List[str] = Field(default_factory=list)
    provenance: List[ProvenanceLink] = Field(default_factory=list)
    similarity_score: float = 1.0
    confidence: float = 1.0
    normalization_status: ClaimNormalizationStatus = ClaimNormalizationStatus.DISTINCT
    created_at: Optional[datetime] = None


class CanonicalDecisionRecord(BaseModel):
    canonical_decision_id: str
    source_decision_ids: List[str] = Field(default_factory=list)
    canonical_subject_id: Optional[str] = None
    canonical_subject_name: Optional[str] = None
    normalized_action: str
    normalized_decision_description: str
    project_id: Optional[str] = None
    stated_status: str
    previous_value: Optional[str] = None
    proposed_value: Optional[str] = None
    resulting_value: Optional[str] = None
    decision_version_ids: List[str] = Field(default_factory=list)
    related_event_ids: List[str] = Field(default_factory=list)
    rationale_ids: List[str] = Field(default_factory=list)
    participant_ids: List[str] = Field(default_factory=list)
    temporal_reference: Optional[str] = None
    identity_confidence: float = 1.0
    resolution_method: str = "DETERMINISTIC_SUBJECT_ACTION"
    resolution_status: DecisionResolutionStatus = DecisionResolutionStatus.EXACT_MATCH
    provenance: List[ProvenanceLink] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class CanonicalEventRecord(BaseModel):
    canonical_event_id: str
    source_event_ids: List[str] = Field(default_factory=list)
    normalized_title: str
    event_type: str
    normalized_description: str
    event_start: Optional[str] = None
    event_end: Optional[str] = None
    timezone: Optional[str] = None
    participant_ids: List[str] = Field(default_factory=list)
    project_ids: List[str] = Field(default_factory=list)
    associated_decision_ids: List[str] = Field(default_factory=list)
    resolution_confidence: float = 1.0
    resolution_status: EventResolutionStatus = EventResolutionStatus.EXACT_MATCH
    provenance: List[ProvenanceLink] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class NormalizedRelationshipRecord(BaseModel):
    relationship_id: str
    source_record_id: str
    source_record_type: str
    target_record_id: str
    target_record_type: str
    relationship_type: str
    confidence: float = 1.0
    resolution_status: NormalizedRelationshipStatus = NormalizedRelationshipStatus.NORMALIZED
    provenance: List[ProvenanceLink] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class ConflictCandidateRecord(BaseModel):
    conflict_candidate_id: str
    conflict_category: ConflictCategory
    involved_record_ids: List[str] = Field(default_factory=list)
    source_document_ids: List[str] = Field(default_factory=list)
    description: str
    comparison_dimensions: Dict[str, Any] = Field(default_factory=dict)
    temporal_overlap: bool = True
    confidence: float = 1.0
    conflict_status: ConflictStatus = ConflictStatus.POTENTIAL_CONFLICT
    unresolved_reason: Optional[str] = None
    provenance: List[ProvenanceLink] = Field(default_factory=list)
    detected_at: Optional[datetime] = None


class NormalizationQualityMetric(BaseModel):
    overall_quality: float = 1.0
    entity_resolution_rate: float = 1.0
    claim_grouping_ratio: float = 1.0
    decision_linkage_count: int = 0
    conflicts_detected_count: int = 0
    provenance_completeness: float = 1.0
    unresolved_records_count: int = 0
    processing_duration_seconds: float = 0.0


# ======================================================================
# MASTER OUTPUT CONTRACT FOR LAYER 5: CLAIM & EVIDENCE VALIDATION
# ======================================================================
class Layer4NormalizedKnowledgeOutput(BaseModel):
    """
    Standardized Normalized Knowledge Representation produced by Layer 4
    for consumption by Layer 5 (Claim & Evidence Validation) and Layer 6 (Unified Store).
    """
    normalization_run_id: str
    document_id: str
    source_id: str
    title: str
    status: NormalizationRunStatus
    canonical_entities: List[CanonicalEntityRecord] = Field(default_factory=list)
    entity_resolutions: List[EntityResolutionOutput] = Field(default_factory=list)
    normalized_claims: List[NormalizedClaimRecord] = Field(default_factory=list)
    canonical_decisions: List[CanonicalDecisionRecord] = Field(default_factory=list)
    canonical_events: List[CanonicalEventRecord] = Field(default_factory=list)
    normalized_relationships: List[NormalizedRelationshipRecord] = Field(default_factory=list)
    conflict_candidates: List[ConflictCandidateRecord] = Field(default_factory=list)
    provenance_records: List[ProvenanceLink] = Field(default_factory=list)
    quality_metrics: NormalizationQualityMetric
    created_at: datetime
