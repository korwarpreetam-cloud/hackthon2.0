from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from backend.app.temporal.enums import (
    TemporalFactStatus,
    TemporalChangeType,
    TemporalSubjectType,
    TemporalComparisonMode,
)


class TemporalFactDTO(BaseModel):
    id: str
    stable_fact_id: str
    subject_entity_id: str
    subject_type: str
    predicate: str
    object_value: str
    numeric_value: Optional[float] = None
    unit: Optional[str] = None
    valid_from: datetime
    valid_to: Optional[datetime] = None
    recorded_at: datetime
    superseded_at: Optional[datetime] = None
    status: str
    change_type: str
    change_reason: Optional[str] = None
    is_retroactive: bool = False
    source_document_id: Optional[str] = None
    source_evidence_id: Optional[str] = None
    source_chunk_id: Optional[str] = None
    source_document_version: Optional[int] = None
    source_document_date: Optional[datetime] = None
    validation_status: str
    confidence_score: float
    classification: str
    created_by: str
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class BitemporalQueryRequest(BaseModel):
    valid_at: Optional[datetime] = None
    known_at: Optional[datetime] = None
    subject_entity_id: Optional[str] = None
    subject_type: Optional[str] = None
    predicate: Optional[str] = None
    classification_max: Optional[str] = "INTERNAL"
    limit: int = 100
    offset: int = 0


class BitemporalQueryResponse(BaseModel):
    query_valid_at: Optional[datetime] = None
    query_known_at: Optional[datetime] = None
    total_count: int
    facts: List[TemporalFactDTO]
    as_of_summary: str


class HistoricalComparisonRequest(BaseModel):
    subject_entity_id: Optional[str] = None
    subject_type: Optional[str] = None
    date_a: datetime
    date_b: datetime
    mode: TemporalComparisonMode = TemporalComparisonMode.VALID_TIME
    known_at: Optional[datetime] = None


class HistoricalComparisonItemDTO(BaseModel):
    subject_entity_id: str
    subject_type: str
    predicate: str
    previous_value: Optional[str] = None
    new_value: Optional[str] = None
    diff_type: str  # ADDED, REMOVED, CHANGED, UNCHANGED
    change_date: Optional[datetime] = None
    change_reason: Optional[str] = None
    is_retroactive: bool = False
    source_document_id: Optional[str] = None
    evidence_quote: Optional[str] = None


class HistoricalComparisonResponse(BaseModel):
    date_a: datetime
    date_b: datetime
    mode: str
    known_at: Optional[datetime] = None
    total_changes: int
    changes: List[HistoricalComparisonItemDTO]
    summary: str


class EntityHistoricalStateDTO(BaseModel):
    subject_entity_id: str
    subject_type: str
    canonical_name: Optional[str] = None
    as_of_valid_time: Optional[datetime] = None
    as_of_transaction_time: Optional[datetime] = None
    reconstructed_attributes: Dict[str, Any]
    active_facts: List[TemporalFactDTO]
    evidence_citations: List[Dict[str, Any]]
    known_conflicts: List[str]


class TimelineEventDTO(BaseModel):
    id: str
    event_timestamp: datetime  # Valid/Event time
    recorded_timestamp: datetime  # Transaction/Recording time
    subject_entity_id: str
    subject_type: str
    event_type: str
    title: str
    description: str
    previous_value: Optional[str] = None
    new_value: Optional[str] = None
    change_reason: Optional[str] = None
    is_retroactive: bool = False
    source_document_id: Optional[str] = None
    evidence_id: Optional[str] = None
    verification_status: str


class TemporalValidationReportDTO(BaseModel):
    is_temporally_consistent: bool
    total_facts_inspected: int
    overlapping_intervals_detected: int
    retroactive_corrections_detected: int
    out_of_order_ingestions_detected: int
    unsupported_effective_dates_detected: int
    anomalies: List[Dict[str, Any]]


class CreateTemporalFactRequest(BaseModel):
    stable_fact_id: Optional[str] = None
    subject_entity_id: str
    subject_type: str
    predicate: str
    object_value: str
    numeric_value: Optional[float] = None
    unit: Optional[str] = None
    valid_from: datetime
    valid_to: Optional[datetime] = None
    recorded_at: Optional[datetime] = None
    change_type: TemporalChangeType = TemporalChangeType.INITIAL_ASSERTION
    change_reason: Optional[str] = None
    is_retroactive: bool = False
    source_document_id: Optional[str] = None
    source_evidence_id: Optional[str] = None
    source_chunk_id: Optional[str] = None
    source_document_version: Optional[int] = None
    source_document_date: Optional[datetime] = None
    validation_status: str = "SUPPORTED"
    confidence_score: float = 1.0
    classification: str = "INTERNAL"
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
