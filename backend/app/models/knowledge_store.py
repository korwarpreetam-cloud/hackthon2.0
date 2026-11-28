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
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from backend.app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeIngestionRun(Base):
    __tablename__ = "knowledge_ingestion_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status = Column(String(32), default="COMPLETED", nullable=False, index=True)
    records_created = Column(Integer, default=0, nullable=False)
    records_updated = Column(Integer, default=0, nullable=False)
    records_unchanged = Column(Integer, default=0, nullable=False)
    records_archived = Column(Integer, default=0, nullable=False)
    versions_created = Column(Integer, default=0, nullable=False)
    relationships_created = Column(Integer, default=0, nullable=False)
    evidence_links_created = Column(Integer, default=0, nullable=False)
    duration_seconds = Column(Float, default=0.0, nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class KnowledgeRecord(Base):
    __tablename__ = "knowledge_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    record_type = Column(String(32), nullable=False, index=True)  # ENTITY, CLAIM, DECISION, EVENT, RATIONALE
    canonical_identifier = Column(String(255), nullable=False, index=True)
    title = Column(String(512), nullable=False, index=True)
    description = Column(Text, nullable=False)
    lifecycle_status = Column(String(32), default="ACTIVE", nullable=False, index=True)
    validation_status = Column(String(32), default="SUPPORTED", nullable=False, index=True)
    confidence_score = Column(Float, default=1.0, nullable=False)
    source_document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    classification = Column(String(32), default="INTERNAL", nullable=False, index=True)
    is_quarantined = Column(Boolean, default=False, nullable=False, index=True)
    version_number = Column(Integer, default=1, nullable=False)
    effective_from = Column(DateTime(timezone=True), nullable=True, index=True)
    effective_to = Column(DateTime(timezone=True), nullable=True, index=True)
    recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships to child typed tables
    entity_detail = relationship("KnowledgeEntity", back_populates="record", uselist=False, cascade="all, delete-orphan")
    claim_detail = relationship("KnowledgeClaim", back_populates="record", uselist=False, cascade="all, delete-orphan")
    decision_detail = relationship("KnowledgeDecision", back_populates="record", uselist=False, cascade="all, delete-orphan")
    event_detail = relationship("KnowledgeEvent", back_populates="record", uselist=False, cascade="all, delete-orphan")
    rationale_detail = relationship("KnowledgeRationale", back_populates="record", uselist=False, cascade="all, delete-orphan")
    versions = relationship("KnowledgeRecordVersion", back_populates="record", cascade="all, delete-orphan")
    evidence_links = relationship("KnowledgeEvidenceLink", back_populates="record", cascade="all, delete-orphan")
    validation_links = relationship("KnowledgeValidationLink", back_populates="record", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_kr_type_canon", "record_type", "canonical_identifier"),
        Index("idx_kr_lifecycle_valid", "lifecycle_status", "validation_status"),
        Index("idx_kr_effective", "effective_from", "effective_to"),
    )


class KnowledgeRecordVersion(Base):
    __tablename__ = "knowledge_record_versions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number = Column(Integer, nullable=False)
    change_type = Column(String(32), default="CREATED", nullable=False)
    change_reason = Column(String(255), nullable=False)
    state_snapshot_json = Column(JSON, nullable=False, default=dict)
    effective_from = Column(DateTime(timezone=True), nullable=True)
    effective_to = Column(DateTime(timezone=True), nullable=True)
    recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    record = relationship("KnowledgeRecord", back_populates="versions")

    __table_args__ = (
        UniqueConstraint("knowledge_record_id", "version_number", name="uq_kr_version"),
    )


class KnowledgeEntity(Base):
    __tablename__ = "knowledge_entities"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    canonical_entity_id = Column(String(64), nullable=False, index=True)
    entity_type = Column(String(32), nullable=False, index=True)
    canonical_name = Column(String(255), nullable=False, index=True)
    normalized_name = Column(String(255), nullable=False, index=True)
    aliases = Column(JSON, nullable=False, default=list)
    attributes_json = Column(JSON, nullable=False, default=dict)

    record = relationship("KnowledgeRecord", back_populates="entity_detail")


class KnowledgeClaim(Base):
    __tablename__ = "knowledge_claims"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    canonical_claim_id = Column(String(64), nullable=False, index=True)
    canonical_subject_id = Column(String(64), nullable=True, index=True)
    normalized_predicate = Column(String(128), nullable=False, index=True)
    normalized_object = Column(Text, nullable=False)
    normalized_value = Column(String(128), nullable=True)
    normalized_unit = Column(String(64), nullable=True)
    polarity = Column(String(16), default="POSITIVE", nullable=False)
    modality = Column(String(16), default="CERTAIN", nullable=False)
    claim_fingerprint = Column(String(64), nullable=False, index=True)

    record = relationship("KnowledgeRecord", back_populates="claim_detail")


class KnowledgeDecision(Base):
    __tablename__ = "knowledge_decisions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    canonical_decision_id = Column(String(64), nullable=False, index=True)
    decision_action = Column(String(64), nullable=False, index=True)
    stated_status = Column(String(64), nullable=False, index=True)
    approval_status = Column(String(64), default="APPROVAL_NOT_STATED", nullable=False)
    authority_status = Column(String(64), default="APPROVER_AUTHORITY_UNVERIFIED", nullable=False)
    approver_canonical_id = Column(String(64), nullable=True, index=True)
    decision_maker_ids = Column(JSON, nullable=False, default=list)
    superseded_by_id = Column(String(64), nullable=True, index=True)
    reversed_by_id = Column(String(64), nullable=True, index=True)
    cycle_detected = Column(Boolean, default=False, nullable=False)

    record = relationship("KnowledgeRecord", back_populates="decision_detail")


class KnowledgeEvent(Base):
    __tablename__ = "knowledge_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    canonical_event_id = Column(String(64), nullable=False, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)
    timezone = Column(String(64), nullable=True)
    participant_ids = Column(JSON, nullable=False, default=list)

    record = relationship("KnowledgeRecord", back_populates="event_detail")


class KnowledgeRationale(Base):
    __tablename__ = "knowledge_rationales"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    canonical_rationale_id = Column(String(64), nullable=False, index=True)
    rationale_type = Column(String(64), default="BUSINESS_DRIVER", nullable=False)
    description = Column(Text, nullable=False)
    related_decision_id = Column(String(64), nullable=True, index=True)
    related_claim_id = Column(String(64), nullable=True, index=True)

    record = relationship("KnowledgeRecord", back_populates="rationale_detail")


class KnowledgeRelationship(Base):
    __tablename__ = "knowledge_relationships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    source_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_node_type = Column(String(32), nullable=False, index=True)
    target_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_node_type = Column(String(32), nullable=False, index=True)
    relationship_type = Column(String(64), nullable=False, index=True)
    confidence = Column(Float, default=1.0, nullable=False)
    lifecycle_status = Column(String(32), default="ACTIVE", nullable=False, index=True)
    effective_from = Column(DateTime(timezone=True), nullable=True)
    effective_to = Column(DateTime(timezone=True), nullable=True)

    # Feature 5: Evidence-backed provenance, bitemporal & verification fields
    organization_id = Column(String(36), default="org-acme-corp", nullable=False, index=True)
    source_document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_document_version = Column(Integer, default=1, nullable=False)
    exact_quote = Column(Text, nullable=True)
    source_location = Column(String(255), nullable=True)
    evidence_classification = Column(String(32), default="INTERNAL", nullable=False, index=True)
    evidence_validation_status = Column(String(32), default="SUPPORTED", nullable=False, index=True)

    valid_from = Column(DateTime(timezone=True), nullable=True, index=True)
    valid_to = Column(DateTime(timezone=True), nullable=True, index=True)
    recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    superseded_at = Column(DateTime(timezone=True), nullable=True, index=True)

    verification_status = Column(String(32), default="CANDIDATE", nullable=False, index=True)
    confidence_score = Column(Float, default=0.8, nullable=False)
    validation_reason = Column(Text, nullable=True)
    reviewed_by_user_id = Column(String(36), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    dispute_reason = Column(Text, nullable=True)

    classification = Column(String(32), default="INTERNAL", nullable=False, index=True)
    is_restricted = Column(Boolean, default=False, nullable=False)

    creation_source = Column(String(64), default="AI_EXTRACTION", nullable=False)
    update_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    evidence_links = relationship("RelationshipEvidenceLink", back_populates="relationship", cascade="all, delete-orphan")
    review_audits = relationship("RelationshipReviewAudit", back_populates="relationship", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_kr_rel_src_tgt", "source_record_id", "target_record_id", "relationship_type"),
        Index("idx_kr_rel_status", "verification_status", "lifecycle_status"),
        Index("idx_kr_rel_temporal", "valid_from", "valid_to", "recorded_at"),
    )


class RelationshipEvidenceLink(Base):
    __tablename__ = "relationship_evidence_links"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    relationship_id = Column(
        String(36),
        ForeignKey("knowledge_relationships.id", ondelete="CASCADE"),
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
    quoted_text = Column(Text, nullable=False)
    source_location = Column(String(255), nullable=True)
    is_direct_evidence = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    relationship = relationship("KnowledgeRelationship", back_populates="evidence_links")


class RelationshipReviewAudit(Base):
    __tablename__ = "relationship_review_audits"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    relationship_id = Column(
        String(36),
        ForeignKey("knowledge_relationships.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(32), nullable=False, index=True)  # VERIFIED, REJECTED, DISPUTED, UPDATED
    actor_user_id = Column(String(36), nullable=False, index=True)
    actor_name = Column(String(255), nullable=False)
    previous_status = Column(String(32), nullable=False)
    new_status = Column(String(32), nullable=False)
    review_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    relationship = relationship("KnowledgeRelationship", back_populates="review_audits")


class KnowledgeEvidenceLink(Base):
    __tablename__ = "knowledge_evidence_links"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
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
    source_chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    quoted_text = Column(Text, nullable=False)
    exact_match = Column(Boolean, default=True, nullable=False)
    offset_validation_status = Column(String(64), default="EXACT_OFFSET_MATCH", nullable=False)
    verification_status = Column(String(32), default="VERIFIED_EXACT", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    record = relationship("KnowledgeRecord", back_populates="evidence_links")


class KnowledgeValidationLink(Base):
    __tablename__ = "knowledge_validation_links"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    validation_run_id = Column(
        String(36),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    validation_outcome = Column(String(32), nullable=False, index=True)
    confidence_score = Column(Float, default=1.0, nullable=False)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    record = relationship("KnowledgeRecord", back_populates="validation_links")


class KnowledgeConflict(Base):
    __tablename__ = "knowledge_conflicts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    primary_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conflicting_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conflict_category = Column(String(64), nullable=False)
    outcome = Column(String(32), default="CONFIRMED_CONTRADICTION", nullable=False, index=True)
    is_genuine_contradiction = Column(Boolean, default=True, nullable=False)
    temporal_evolution_explanation = Column(Text, nullable=True)
    status = Column(String(32), default="ACTIVE", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class KnowledgeSearchIndex(Base):
    __tablename__ = "knowledge_search_indices"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    knowledge_record_id = Column(
        String(36),
        ForeignKey("knowledge_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    title = Column(String(512), nullable=False, index=True)
    searchable_text = Column(Text, nullable=False)
    entity_names = Column(JSON, nullable=False, default=list)
    project_id = Column(String(36), nullable=True, index=True)
    classification = Column(String(32), default="INTERNAL", nullable=False, index=True)
    record_type = Column(String(32), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class KnowledgeReconciliationRun(Base):
    __tablename__ = "knowledge_reconciliation_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    total_records_checked = Column(Integer, default=0, nullable=False)
    duplicates_detected = Column(Integer, default=0, nullable=False)
    orphans_detected = Column(Integer, default=0, nullable=False)
    broken_provenance_detected = Column(Integer, default=0, nullable=False)
    cycles_detected = Column(Integer, default=0, nullable=False)
    is_consistent = Column(Boolean, default=True, nullable=False)
    details = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
