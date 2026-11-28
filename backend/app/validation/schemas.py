from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from backend.app.validation.enums import (
    EvidenceVerificationOutcome,
    ClaimValidationOutcome,
    ContradictionOutcome,
    ApprovalValidationOutcome,
    DecisionState,
    TemporalValidationOutcome,
    QuantitativeValidationOutcome,
    EvidenceIndependenceStatus,
    HumanReviewStatus,
    ValidationRunStatus,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceVerificationRecord(BaseModel):
    evidence_id: str
    source_document_id: str
    source_version_id: Optional[str] = None
    source_chunk_id: Optional[str] = None
    source_record_id: Optional[str] = None
    quoted_text: str
    verification_status: EvidenceVerificationOutcome
    exact_match: bool = True
    offset_validation_status: str = "EXACT_OFFSET_MATCH"
    comparison_method: str = "EXACT_CHARACTER_VERIFICATION"
    source_integrity_status: str = "INTACT"
    validation_reason: str
    verified_at: datetime = Field(default_factory=utc_now)


class ValidatedClaimRecord(BaseModel):
    validated_claim_id: str
    normalized_claim_id: str
    canonical_claim_text: str
    validation_outcome: ClaimValidationOutcome
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    contradicting_evidence_ids: List[str] = Field(default_factory=list)
    temporal_status: TemporalValidationOutcome = TemporalValidationOutcome.CURRENT
    confidence_score: float = 1.0
    explanation: str
    unresolved_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)


class ValidatedDecisionRecord(BaseModel):
    validated_decision_id: str
    canonical_decision_id: str
    decision_title: str
    stated_status: str
    approval_status: ApprovalValidationOutcome
    authority_status: ApprovalValidationOutcome
    approver_canonical_id: Optional[str] = None
    authority_policy_id: Optional[str] = None
    decision_history_valid: bool = True
    cycle_detected: bool = False
    superseded_by_id: Optional[str] = None
    reversed_by_id: Optional[str] = None
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    explanation: str
    created_at: datetime = Field(default_factory=utc_now)


class ValidatedEventRecord(BaseModel):
    validated_event_id: str
    canonical_event_id: str
    event_title: str
    event_type: str
    temporal_status: TemporalValidationOutcome = TemporalValidationOutcome.CURRENT
    occurred_date_validated: bool = True
    participant_ids: List[str] = Field(default_factory=list)
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    explanation: str
    created_at: datetime = Field(default_factory=utc_now)


class ContradictionAssessmentRecord(BaseModel):
    contradiction_id: str
    conflict_candidate_id: str
    conflict_category: str
    primary_record_id: str
    conflicting_record_id: str
    outcome: ContradictionOutcome
    is_genuine_contradiction: bool
    temporal_evolution_explanation: Optional[str] = None
    currency_conversion_metadata: Optional[Dict[str, Any]] = None
    explanation: str
    created_at: datetime = Field(default_factory=utc_now)


class SourceReliabilityAssessmentRecord(BaseModel):
    assessment_id: str
    document_id: str
    independence_status: EvidenceIndependenceStatus
    corroboration_count: int = 1
    independent_source_count: int = 1
    shared_lineage_document_ids: List[str] = Field(default_factory=list)
    reliability_explanation: str
    created_at: datetime = Field(default_factory=utc_now)


class ValidationConfidenceDimension(BaseModel):
    overall_confidence: float = 1.0
    evidence_integrity: float = 1.0
    claim_support: float = 1.0
    source_independence: float = 1.0
    temporal_confidence: float = 1.0
    authority_confidence: float = 1.0
    explanation: str = "Deterministic evidence validation evaluated across 5 dimensions."


class ValidationQualityMetric(BaseModel):
    total_claims_evaluated: int = 0
    supported_claims_count: int = 0
    contradicted_claims_count: int = 0
    decisions_evaluated: int = 0
    authority_verified_count: int = 0
    conflicts_evaluated: int = 0
    confirmed_contradictions_count: int = 0
    temporal_updates_count: int = 0
    evidence_integrity_score: float = 1.0
    review_tasks_generated: int = 0


class HumanReviewTaskRecord(BaseModel):
    review_id: str
    target_record_id: str
    target_record_type: str
    reason: str
    priority: str = "MEDIUM"
    status: HumanReviewStatus = HumanReviewStatus.PENDING
    assigned_to: Optional[str] = None
    reviewer_comments: Optional[str] = None
    resolution_decision: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    resolved_at: Optional[datetime] = None


# ======================================================================
# MASTER OUTPUT CONTRACT FOR LAYER 6: UNIFIED KNOWLEDGE STORE
# ======================================================================
class Layer5ValidatedKnowledgeOutput(BaseModel):
    """
    Standardized Validated Knowledge Representation produced by Layer 5
    for consumption by Layer 6 (Unified Knowledge Store) and Downstream Intelligence.
    """
    validation_run_id: str
    document_id: str
    source_id: str
    title: str
    status: ValidationRunStatus
    evidence_verifications: List[EvidenceVerificationRecord] = Field(default_factory=list)
    validated_claims: List[ValidatedClaimRecord] = Field(default_factory=list)
    validated_decisions: List[ValidatedDecisionRecord] = Field(default_factory=list)
    validated_events: List[ValidatedEventRecord] = Field(default_factory=list)
    contradiction_assessments: List[ContradictionAssessmentRecord] = Field(default_factory=list)
    reliability_assessments: List[SourceReliabilityAssessmentRecord] = Field(default_factory=list)
    human_review_tasks: List[HumanReviewTaskRecord] = Field(default_factory=list)
    confidence_summary: ValidationConfidenceDimension
    quality_metrics: ValidationQualityMetric
    created_at: datetime
