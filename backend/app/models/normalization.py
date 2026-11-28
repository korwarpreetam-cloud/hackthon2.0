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


class NormalizationRun(Base):
    __tablename__ = "normalization_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status = Column(String(32), default="COMPLETED", nullable=False, index=True)
    quality_metrics = Column(JSON, nullable=False, default=dict)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_normalization_runs_doc_status", "document_id", "status"),
    )


class CanonicalEntity(Base):
    __tablename__ = "canonical_entities"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    entity_type = Column(String(32), nullable=False, index=True)
    canonical_name = Column(String(255), nullable=False, index=True)
    aliases = Column(JSON, nullable=False, default=list)
    external_ids = Column(JSON, nullable=False, default=dict)
    resolution_status = Column(
        String(32), default="CANONICAL", nullable=False, index=True
    )
    resolution_method = Column(String(32), default="EXACT_MATCH", nullable=False)
    confidence_score = Column(Float, nullable=False, default=1.0)
    attributes = Column(JSON, nullable=False, default=dict)
    classification = Column(String(32), nullable=False, default="INTERNAL")
    department_id = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    __table_args__ = (
        Index("ix_canonical_entities_type_name", "entity_type", "canonical_name"),
    )


class EntityResolutionRecord(Base):
    __tablename__ = "entity_resolution_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    canonical_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    extracted_entity_id = Column(
        String(36),
        ForeignKey("extracted_entity_mentions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    mention_text = Column(String(255), nullable=False, index=True)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(String(64), nullable=True)
    resolution_method = Column(String(32), nullable=False)
    confidence_score = Column(Float, nullable=False, default=1.0)
    context_snippet = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class NormalizedClaim(Base):
    __tablename__ = "normalized_claims"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    canonical_claim_text = Column(Text, nullable=False)
    subject_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    predicate = Column(String(128), nullable=False, index=True)
    object_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    object_value = Column(Text, nullable=True)
    object_unit = Column(String(32), nullable=True)
    object_numeric_value = Column(Float, nullable=True)
    temporal_anchor = Column(String(128), nullable=True)
    temporal_date = Column(DateTime(timezone=True), nullable=True)
    normalization_status = Column(
        String(32), default="CANONICAL", nullable=False, index=True
    )
    confidence_score = Column(Float, nullable=False, default=1.0)
    fingerprint = Column(String(64), nullable=False, index=True)
    classification = Column(String(32), nullable=False, default="INTERNAL")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ClaimGroupMember(Base):
    __tablename__ = "claim_group_members"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    normalized_claim_id = Column(
        String(64),
        ForeignKey("normalized_claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    extracted_claim_id = Column(
        String(36),
        ForeignKey("extracted_claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_primary = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class CanonicalDecision(Base):
    __tablename__ = "canonical_decisions"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    title = Column(String(255), nullable=False)
    canonical_decision_text = Column(Text, nullable=False)
    maker_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    decided_date = Column(DateTime(timezone=True), nullable=True)
    stated_status = Column(
        String(32), default="APPROVED_AS_STATED", nullable=False, index=True
    )
    scope = Column(String(255), nullable=True)
    resolution_status = Column(
        String(32), default="CANONICAL", nullable=False, index=True
    )
    previous_decision_id = Column(
        String(64),
        ForeignKey("canonical_decisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    classification = Column(String(32), nullable=False, default="INTERNAL")
    category = Column(String(64), nullable=True, default="GENERAL")
    project_id = Column(String(64), nullable=True, index=True)
    department = Column(String(128), nullable=True)
    approver_id = Column(String(64), nullable=True, index=True)
    authority_status = Column(String(64), default="UNKNOWN_AUTHORITY", nullable=False)
    decision_status = Column(String(64), default="PROPOSED", nullable=False, index=True)
    decision_conditions = Column(JSON, default=list, nullable=False)
    proposed_amount = Column(Float, nullable=True)
    approved_amount = Column(Float, nullable=True)
    currency = Column(String(16), default="INR", nullable=False)
    effective_date = Column(DateTime(timezone=True), nullable=True)
    revocation_date = Column(DateTime(timezone=True), nullable=True)
    superseded_by_id = Column(String(64), nullable=True)
    confidence_status = Column(String(64), default="CONFIDENTLY_SUPPORTED", nullable=False)
    evidence_status = Column(String(64), default="SUPPORTED", nullable=False)
    source_document_id = Column(String(36), nullable=True, index=True)
    supporting_evidence_ids = Column(JSON, default=list, nullable=False)
    contradicting_evidence_ids = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class DecisionGroupMember(Base):
    __tablename__ = "decision_group_members"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    canonical_decision_id = Column(
        String(64),
        ForeignKey("canonical_decisions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    extracted_decision_id = Column(
        String(36),
        ForeignKey("extracted_decisions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_primary = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class CanonicalEvent(Base):
    __tablename__ = "canonical_events"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    title = Column(String(255), nullable=False)
    canonical_description = Column(Text, nullable=False)
    event_type = Column(String(64), nullable=False, default="MILESTONE")
    occurred_date = Column(DateTime(timezone=True), nullable=True)
    temporal_anchor = Column(String(128), nullable=True)
    primary_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resolution_status = Column(
        String(32), default="CANONICAL", nullable=False, index=True
    )
    classification = Column(String(32), nullable=False, default="INTERNAL")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class EventGroupMember(Base):
    __tablename__ = "event_group_members"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    canonical_event_id = Column(
        String(64),
        ForeignKey("canonical_events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    extracted_event_id = Column(
        String(36),
        ForeignKey("extracted_events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_primary = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class NormalizedRelationship(Base):
    __tablename__ = "normalized_relationships"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    source_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relationship_type = Column(String(64), nullable=False, index=True)
    target_entity_id = Column(
        String(64),
        ForeignKey("canonical_entities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(String(32), default="CONFIRMED", nullable=False)
    confidence_score = Column(Float, nullable=False, default=1.0)
    temporal_anchor = Column(String(128), nullable=True)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    classification = Column(String(32), nullable=False, default="INTERNAL")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    __table_args__ = (
        Index("ix_norm_rel_src_tgt", "source_entity_id", "target_entity_id", "relationship_type"),
    )


class ConflictCandidate(Base):
    __tablename__ = "conflict_candidates"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    category = Column(String(32), nullable=False, index=True)
    status = Column(String(32), default="DETECTED", nullable=False, index=True)
    primary_record_id = Column(String(64), nullable=True)
    conflicting_record_id = Column(String(64), nullable=True)
    record_type = Column(String(32), nullable=False, default="CLAIM")
    description = Column(Text, nullable=False)
    detection_rationale = Column(Text, nullable=False)
    temporal_explanation = Column(Text, nullable=True)
    involved_document_ids = Column(JSON, nullable=False, default=list)
    confidence_score = Column(Float, nullable=False, default=1.0)
    classification = Column(String(32), nullable=False, default="INTERNAL")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class NormalizationReviewQueue(Base):
    __tablename__ = "normalization_review_queue"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    item_type = Column(String(32), nullable=False, index=True)
    item_id = Column(String(64), nullable=False, index=True)
    reason = Column(Text, nullable=False)
    status = Column(String(32), default="PENDING", nullable=False, index=True)
    assigned_to = Column(String(64), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class ProvenanceRecord(Base):
    __tablename__ = "provenance_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    target_id = Column(String(64), nullable=False, index=True)
    target_type = Column(String(32), nullable=False, index=True)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(String(64), nullable=True)
    source_id = Column(String(128), nullable=True)
    raw_quote = Column(Text, nullable=True)
    char_start = Column(Integer, nullable=True)
    char_end = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        Index("ix_provenance_target", "target_id", "target_type"),
    )
