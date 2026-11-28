import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    JSON,
    Index,
)
from sqlalchemy.orm import relationship
from backend.app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ValidationRun(Base):
    __tablename__ = "validation_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    normalization_run_id = Column(
        String(36),
        ForeignKey("normalization_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status = Column(String(32), default="COMPLETED", nullable=False, index=True)
    quality_metrics = Column(JSON, nullable=False, default=dict)
    confidence_summary = Column(JSON, nullable=False, default=dict)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_validation_runs_doc_status", "document_id", "status"),
    )


class EvidenceVerification(Base):
    __tablename__ = "evidence_verifications"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_id = Column(String(64), nullable=False, index=True)
    source_document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_chunk_id = Column(String(64), nullable=True)
    quoted_text = Column(Text, nullable=False)
    verification_status = Column(String(64), nullable=False, index=True)
    exact_match = Column(Boolean, default=True, nullable=False)
    offset_validation_status = Column(String(64), nullable=False, default="EXACT_OFFSET_MATCH")
    comparison_method = Column(String(64), nullable=False, default="EXACT_CHARACTER_VERIFICATION")
    source_integrity_status = Column(String(64), nullable=False, default="INTACT")
    validation_reason = Column(Text, nullable=False)
    verified_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ValidatedClaim(Base):
    __tablename__ = "validated_claims"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    normalized_claim_id = Column(String(64), nullable=False, index=True)
    canonical_claim_text = Column(Text, nullable=False)
    validation_outcome = Column(String(64), nullable=False, index=True)
    supporting_evidence_ids = Column(JSON, nullable=False, default=list)
    contradicting_evidence_ids = Column(JSON, nullable=False, default=list)
    temporal_status = Column(String(64), nullable=False, default="CURRENT")
    confidence_score = Column(Float, nullable=False, default=1.0)
    explanation = Column(Text, nullable=False)
    unresolved_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ValidatedDecision(Base):
    __tablename__ = "validated_decisions"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    canonical_decision_id = Column(String(64), nullable=False, index=True)
    decision_title = Column(String(255), nullable=False)
    stated_status = Column(String(64), nullable=False)
    approval_status = Column(String(64), nullable=False, index=True)
    authority_status = Column(String(64), nullable=False, index=True)
    approver_canonical_id = Column(String(64), nullable=True)
    authority_policy_id = Column(String(64), nullable=True)
    decision_history_valid = Column(Boolean, default=True, nullable=False)
    cycle_detected = Column(Boolean, default=False, nullable=False)
    superseded_by_id = Column(String(64), nullable=True)
    reversed_by_id = Column(String(64), nullable=True)
    supporting_evidence_ids = Column(JSON, nullable=False, default=list)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ValidatedEvent(Base):
    __tablename__ = "validated_events"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    canonical_event_id = Column(String(64), nullable=False, index=True)
    event_title = Column(String(255), nullable=False)
    event_type = Column(String(64), nullable=False)
    temporal_status = Column(String(64), nullable=False, default="CURRENT")
    occurred_date_validated = Column(Boolean, default=True, nullable=False)
    participant_ids = Column(JSON, nullable=False, default=list)
    supporting_evidence_ids = Column(JSON, nullable=False, default=list)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ContradictionAssessment(Base):
    __tablename__ = "contradiction_assessments"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conflict_candidate_id = Column(String(64), nullable=False, index=True)
    conflict_category = Column(String(64), nullable=False)
    primary_record_id = Column(String(64), nullable=False)
    conflicting_record_id = Column(String(64), nullable=False)
    outcome = Column(String(64), nullable=False, index=True)
    is_genuine_contradiction = Column(Boolean, default=True, nullable=False)
    temporal_evolution_explanation = Column(Text, nullable=True)
    currency_conversion_metadata = Column(JSON, nullable=True)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class SourceReliabilityAssessment(Base):
    __tablename__ = "source_reliability_assessments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    independence_status = Column(String(64), nullable=False, default="INDEPENDENT")
    corroboration_count = Column(Integer, default=1, nullable=False)
    independent_source_count = Column(Integer, default=1, nullable=False)
    shared_lineage_document_ids = Column(JSON, nullable=False, default=list)
    reliability_explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class HumanReviewTask(Base):
    __tablename__ = "human_review_tasks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    target_record_id = Column(String(64), nullable=False, index=True)
    target_record_type = Column(String(64), nullable=False)
    reason = Column(Text, nullable=False)
    priority = Column(String(32), default="MEDIUM", nullable=False)
    status = Column(String(32), default="PENDING", nullable=False, index=True)
    assigned_to = Column(String(64), nullable=True)
    reviewer_comments = Column(Text, nullable=True)
    resolution_decision = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class AuthorityPolicy(Base):
    __tablename__ = "authority_policies"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    policy_name = Column(String(128), unique=True, nullable=False)
    department = Column(String(128), nullable=True)
    max_financial_limit = Column(Float, nullable=True)
    required_role = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
