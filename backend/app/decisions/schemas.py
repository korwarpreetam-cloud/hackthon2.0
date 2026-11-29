from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from backend.app.decisions.enums import (
    DecisionLifecycleStatus,
    EvidenceClassification,
    AuthorityValidationOutcome,
)


class DecisionEvidenceItemDTO(BaseModel):
    evidence_id: str
    source_document_id: str
    source_document_name: Optional[str] = None
    source_chunk_id: Optional[str] = None
    page_number: Optional[int] = None
    char_offsets: Optional[Dict[str, int]] = None
    exact_quote: str
    evidence_classification: EvidenceClassification
    validation_status: str = "SUPPORTED"
    evidence_timestamp: Optional[datetime] = None
    extracted_actor: Optional[str] = None


class DecisionHistoryItemDTO(BaseModel):
    id: str
    decision_id: str
    previous_status: Optional[str] = None
    new_status: str
    transition_reason: str
    actor_id: Optional[str] = None
    actor_role: Optional[str] = None
    authority_status: Optional[str] = None
    evidence_id: Optional[str] = None
    source_document_id: Optional[str] = None
    created_at: datetime
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DecisionCreateDTO(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: str = Field(..., min_length=5)
    category: Optional[str] = "GENERAL"
    project_id: Optional[str] = None
    department: Optional[str] = None
    approver_id: Optional[str] = None
    decision_status: DecisionLifecycleStatus = DecisionLifecycleStatus.PROPOSED
    initial_status: Optional[DecisionLifecycleStatus] = None
    decision_conditions: List[str] = Field(default_factory=list)
    proposed_amount: Optional[float] = None
    approved_amount: Optional[float] = None
    currency: str = "INR"
    effective_date: Optional[datetime] = None
    source_document_id: Optional[str] = None
    initial_reason: Optional[str] = None
    actor_id: Optional[str] = None
    evidence_ids: Optional[List[str]] = Field(default_factory=list)
    evidence: Optional[List[DecisionEvidenceItemDTO]] = Field(default_factory=list)

    def model_post_init(self, __context: Any) -> None:
        if self.initial_status is not None:
            self.decision_status = self.initial_status


class DecisionUpdateDTO(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = None
    project_id: Optional[str] = None
    department: Optional[str] = None
    approver_id: Optional[str] = None
    decision_conditions: Optional[List[str]] = None
    proposed_amount: Optional[float] = None
    approved_amount: Optional[float] = None
    currency: Optional[str] = None
    effective_date: Optional[datetime] = None


class DecisionTransitionRequestDTO(BaseModel):
    target_status: DecisionLifecycleStatus
    transition_reason: Optional[str] = None
    reason: Optional[str] = None
    actor_id: Optional[str] = None
    actor_role: Optional[str] = None
    approver_id: Optional[str] = None
    approved_amount: Optional[float] = None
    currency: Optional[str] = None
    evidence_id: Optional[str] = None
    source_document_id: Optional[str] = None
    conditions: Optional[List[str]] = None
    superseded_by_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    def model_post_init(self, __context: Any) -> None:
        if self.reason is not None and not self.transition_reason:
            self.transition_reason = self.reason
        if not self.transition_reason:
            self.transition_reason = f"Transitioned to {self.target_status.value}"


class DecisionReviewRequestDTO(BaseModel):
    review_action: Optional[str] = None
    action: Optional[str] = None
    reviewer_comments: Optional[str] = None
    reason: Optional[str] = None
    reviewer_id: Optional[str] = None
    target_status: Optional[DecisionLifecycleStatus] = None
    resolution_details: Optional[Dict[str, Any]] = None
    resolution_notes: Optional[str] = None
    override_authority: bool = False

    def model_post_init(self, __context: Any) -> None:
        if self.action is not None and not self.review_action:
            self.review_action = self.action
        if not self.review_action:
            self.review_action = "CONFIRM"
        if self.reason is not None and not self.reviewer_comments:
            self.reviewer_comments = self.reason
        if not self.reviewer_comments:
            self.reviewer_comments = f"Reviewed with action {self.review_action}"


# Backwards compatibility and convenience aliases
DecisionCreateRequest = DecisionCreateDTO
DecisionTransitionRequest = DecisionTransitionRequestDTO
DecisionReviewRequest = DecisionReviewRequestDTO


class DecisionListItemDTO(BaseModel):
    id: str
    title: str
    category: str
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    department: Optional[str] = None
    decision_maker_id: Optional[str] = None
    decision_maker_name: Optional[str] = None
    approver_id: Optional[str] = None
    approver_name: Optional[str] = None
    authority_status: str
    decision_status: str
    proposed_amount: Optional[float] = None
    approved_amount: Optional[float] = None
    currency: str
    effective_date: Optional[datetime] = None
    last_updated: datetime
    evidence_status: str
    confidence_status: str
    has_conflicting_evidence: bool = False
    evidence_count: int = 0


class DecisionDetailResponseDTO(BaseModel):
    id: str
    title: str
    description: str
    category: str
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    department: Optional[str] = None
    decision_maker_id: Optional[str] = None
    decision_maker_name: Optional[str] = None
    approver_id: Optional[str] = None
    approver_name: Optional[str] = None
    authority_status: str
    authority_explanation: str
    decision_status: str
    decision_conditions: List[str] = Field(default_factory=list)
    proposed_amount: Optional[float] = None
    approved_amount: Optional[float] = None
    currency: str
    effective_date: Optional[datetime] = None
    revocation_date: Optional[datetime] = None
    superseded_by_id: Optional[str] = None
    superseded_by_title: Optional[str] = None
    previous_decision_id: Optional[str] = None
    previous_decision_title: Optional[str] = None
    evidence_status: str
    confidence_status: str
    source_document_id: Optional[str] = None
    supporting_evidence: List[DecisionEvidenceItemDTO] = Field(default_factory=list)
    contradicting_evidence: List[DecisionEvidenceItemDTO] = Field(default_factory=list)
    history: List[DecisionHistoryItemDTO] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DecisionDashboardMetricsDTO(BaseModel):
    total_decisions: int
    approved_decisions: int
    proposed_decisions: int
    under_review_decisions: int
    revoked_decisions: int
    conditionally_approved_decisions: int
    implemented_decisions: int
    superseded_decisions: int
    requires_human_review_count: int
    conflicting_evidence_count: int


class RelatedDecisionDTO(BaseModel):
    decision_id: str
    title: str
    relationship_type: str  # "SUPERSEDES", "SUPERSEDED_BY", "REPLACES", "CONFLICTS_WITH", "SAME_PROJECT"
    decision_status: str
    effective_date: Optional[datetime] = None


class DecisionComparisonEventItemDTO(BaseModel):
    event_id: str
    event_type: str  # "PROPOSAL", "DISCUSSION", "APPROVAL", "IMPLEMENTATION", "AMENDMENT", "REVERSAL", "SUPERSESSION"
    title: str
    description: str
    valid_time: Optional[datetime] = None  # When the event was effective / occurred
    recorded_time: Optional[datetime] = None  # When the system recorded it
    actor_id: Optional[str] = None
    actor_name: Optional[str] = None
    actor_role: Optional[str] = None
    authority_status: Optional[str] = None  # AUTHORIZED_APPROVER, PROPOSAL_ONLY, etc.
    rationale: Optional[str] = None
    conditions: List[str] = Field(default_factory=list)
    source_document_id: Optional[str] = None
    source_document_name: Optional[str] = None
    source_type: Optional[str] = None  # PDF, MESSAGE, MEETING, TICKET, TEXT
    source_version: Optional[int] = 1
    exact_quote: Optional[str] = None
    source_location: Optional[str] = None
    evidence_validation_status: str = "SUPPORTED"
    has_conflict_warning: bool = False
    conflict_details: Optional[str] = None
    is_missing_evidence: bool = False


class DecisionComparisonEvidenceItemDTO(BaseModel):
    evidence_id: str
    source_document_id: Optional[str] = None
    source_document_name: Optional[str] = None
    source_type: Optional[str] = None
    source_version: Optional[int] = 1
    exact_quote: Optional[str] = None
    source_location: Optional[str] = None
    classification: str = "INTERNAL"
    validation_status: str = "SUPPORTED"
    has_conflict: bool = False
    conflict_summary: Optional[str] = None
    is_missing_evidence: bool = False


class DecisionComparisonNodeDTO(BaseModel):
    id: str
    title: str
    description: str
    category: str
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    department: Optional[str] = None
    lifecycle_status: str  # PROPOSED, APPROVED, IMPLEMENTED, REJECTED, SUPERSEDED, REVOKED
    stated_status: str
    authority_status: str
    authority_explanation: str
    decision_maker_id: Optional[str] = None
    decision_maker_name: Optional[str] = None
    approver_id: Optional[str] = None
    approver_name: Optional[str] = None
    proposed_amount: Optional[float] = None
    approved_amount: Optional[float] = None
    currency: str = "INR"
    effective_date: Optional[datetime] = None
    valid_time_label: str = "Unknown Date"
    recorded_time_label: str = "Unknown Date"
    created_at: datetime
    updated_at: datetime
    conditions: List[str] = Field(default_factory=list)
    events: List[DecisionComparisonEventItemDTO] = Field(default_factory=list)
    supporting_evidence: List[DecisionComparisonEvidenceItemDTO] = Field(default_factory=list)
    contradicting_evidence: List[DecisionComparisonEvidenceItemDTO] = Field(default_factory=list)
    has_conflicts: bool = False
    conflict_notes: Optional[str] = None
    classification: str = "INTERNAL"


class DecisionComparisonDifferenceDTO(BaseModel):
    field: str
    label: str
    values: Dict[str, Any] = Field(default_factory=dict)
    summary: str


class DecisionComparisonResponseDTO(BaseModel):
    decisions: List[DecisionComparisonNodeDTO]
    differences: List[DecisionComparisonDifferenceDTO]
    timeline: List[DecisionComparisonEventItemDTO]
    overall_summary: str
    total_compared: int
    restricted_count: int = 0

