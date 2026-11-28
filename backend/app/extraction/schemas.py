from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.app.extraction.enums import (
    ClaimType,
    Polarity,
    Modality,
    DecisionStatus,
    DecisionAction,
    EventType,
    EventStatus,
    EntityType,
    RationaleType,
    EvidenceRelation,
    ExtractedRelationshipType,
    ExtractedRelationshipStatus,
    ExtractionRunStatus,
)


class EvidenceItem(BaseModel):
    evidence_id: Optional[str] = None
    chunk_id: str
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    start_position: Optional[int] = None
    end_position: Optional[int] = None
    quoted_text: str
    evidence_relation: EvidenceRelation = EvidenceRelation.SUPPORTS


class ClaimItem(BaseModel):
    claim_id: Optional[str] = None
    document_id: Optional[str] = None
    source_id: Optional[str] = None
    chunk_id: Optional[str] = None
    original_text: str
    normalized_statement: str
    subject_text: Optional[str] = None
    predicate: Optional[str] = None
    object_text: Optional[str] = None
    claim_type: ClaimType = ClaimType.FACTUAL
    polarity: Polarity = Polarity.POSITIVE
    modality: Modality = Modality.CERTAIN
    temporal_expression: Optional[str] = None
    extracted_entities: List[str] = Field(default_factory=list)
    extraction_confidence: float = 1.0
    evidence_references: List[EvidenceItem] = Field(default_factory=list)
    extraction_method: str = "LLM_STRUCTURED"
    extraction_model: Optional[str] = None
    prompt_version: Optional[str] = None
    created_at: Optional[datetime] = None


class DecisionItem(BaseModel):
    decision_record_id: Optional[str] = None
    document_id: Optional[str] = None
    source_id: Optional[str] = None
    chunk_id: Optional[str] = None
    decision_title: str
    decision_description: str
    decision_action: DecisionAction = DecisionAction.GENERAL
    decision_subject: str
    previous_value: Optional[str] = None
    proposed_value: Optional[str] = None
    resulting_value: Optional[str] = None
    stated_status: DecisionStatus = DecisionStatus.APPROVED_AS_STATED
    mentioned_decision_makers: List[str] = Field(default_factory=list)
    mentioned_approvers: List[str] = Field(default_factory=list)
    rationale_references: List[str] = Field(default_factory=list)
    related_event_ids: List[str] = Field(default_factory=list)
    evidence_references: List[EvidenceItem] = Field(default_factory=list)
    extraction_confidence: float = 1.0
    extraction_model: Optional[str] = None
    prompt_version: Optional[str] = None
    created_at: Optional[datetime] = None


class EventItem(BaseModel):
    event_id: Optional[str] = None
    document_id: Optional[str] = None
    source_id: Optional[str] = None
    chunk_id: Optional[str] = None
    event_type: EventType = EventType.OTHER
    event_title: str
    event_description: str
    participants: List[str] = Field(default_factory=list)
    project_references: List[str] = Field(default_factory=list)
    event_time: Optional[str] = None
    event_time_expression: Optional[str] = None
    event_location: Optional[str] = None
    event_status: EventStatus = EventStatus.COMPLETED
    related_decision_ids: List[str] = Field(default_factory=list)
    evidence_references: List[EvidenceItem] = Field(default_factory=list)
    extraction_confidence: float = 1.0
    created_at: Optional[datetime] = None


class EntityMentionItem(BaseModel):
    entity_mention_id: Optional[str] = None
    document_id: Optional[str] = None
    source_id: Optional[str] = None
    chunk_id: Optional[str] = None
    original_text: str
    entity_type: EntityType = EntityType.ORGANIZATION
    canonical_entity_id: Optional[str] = None
    canonical_entity_type: Optional[str] = None
    resolution_status: str = "RESOLVED"
    mention_context: Optional[str] = None
    evidence_references: List[EvidenceItem] = Field(default_factory=list)
    extraction_confidence: float = 1.0


class RationaleItem(BaseModel):
    rationale_id: Optional[str] = None
    document_id: Optional[str] = None
    chunk_id: Optional[str] = None
    related_decision_id: Optional[str] = None
    rationale_text: str
    rationale_type: RationaleType = RationaleType.BUSINESS_JUSTIFICATION
    supporting_statement: str
    mentioned_constraints: List[str] = Field(default_factory=list)
    mentioned_risks: List[str] = Field(default_factory=list)
    mentioned_benefits: List[str] = Field(default_factory=list)
    evidence_references: List[EvidenceItem] = Field(default_factory=list)
    extraction_confidence: float = 1.0


class RelationshipCandidateItem(BaseModel):
    relationship_id: Optional[str] = None
    source_record_id: str
    source_record_type: str
    target_record_id: str
    target_record_type: str
    relationship_type: ExtractedRelationshipType = ExtractedRelationshipType.RELATES_TO
    evidence_references: List[EvidenceItem] = Field(default_factory=list)
    extraction_confidence: float = 1.0
    resolution_status: ExtractedRelationshipStatus = ExtractedRelationshipStatus.CANDIDATE
    created_at: Optional[datetime] = None


class ExtractionQualityMetric(BaseModel):
    overall_confidence: float = 1.0
    evidence_grounding_score: float = 1.0
    claims_count: int = 0
    decisions_count: int = 0
    events_count: int = 0
    entities_count: int = 0
    rationales_count: int = 0
    relationships_count: int = 0
    missing_evidence_count: int = 0
    ambiguous_records_count: int = 0
    llm_provider: str = "mock"
    llm_model: str = "default"
    prompt_version: str = "1.0.0"
    tokens_used: int = 0
    extraction_duration_seconds: float = 0.0


# ======================================================================
# MASTER OUTPUT CONTRACT FOR LAYER 4 (NORMALIZATION) & LAYER 5 (VALIDATION)
# ======================================================================
class DocumentExtractionOutput(BaseModel):
    """
    Standardized Extraction Output produced by Layer 3 for consumption
    by Layer 4 (Normalization & Entity Resolution) and Layer 5 (Claim & Evidence Validation).
    """
    extraction_run_id: str
    document_id: str
    source_id: str
    source_type: str
    title: str
    status: ExtractionRunStatus
    claims: List[ClaimItem] = Field(default_factory=list)
    decisions: List[DecisionItem] = Field(default_factory=list)
    events: List[EventItem] = Field(default_factory=list)
    entity_mentions: List[EntityMentionItem] = Field(default_factory=list)
    rationales: List[RationaleItem] = Field(default_factory=list)
    evidence_records: List[EvidenceItem] = Field(default_factory=list)
    candidate_relationships: List[RelationshipCandidateItem] = Field(default_factory=list)
    quality_metrics: ExtractionQualityMetric
    created_at: datetime
