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


class ExtractionRun(Base):
    __tablename__ = "extraction_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(String(32), default="COMPLETED", nullable=False, index=True)
    # PENDING, PROCESSING, PARTIALLY_COMPLETED, COMPLETED, FAILED, RETRY_PENDING
    llm_provider = Column(String(64), nullable=False, default="mock")
    llm_model = Column(String(128), nullable=False, default="default")
    prompt_version = Column(String(32), nullable=False, default="1.0.0")
    quality_metrics = Column(JSON, nullable=False, default=dict)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_extraction_runs_doc_status", "document_id", "status"),
    )


class ExtractedClaim(Base):
    __tablename__ = "extracted_claims"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    original_text = Column(Text, nullable=False)
    normalized_statement = Column(Text, nullable=False)
    subject_text = Column(String(512), nullable=True)
    predicate = Column(String(255), nullable=True)
    object_text = Column(Text, nullable=True)
    claim_type = Column(String(64), default="FACTUAL", nullable=False, index=True)
    polarity = Column(String(32), default="POSITIVE", nullable=False)
    modality = Column(String(32), default="CERTAIN", nullable=False)
    temporal_expression = Column(String(255), nullable=True)
    extracted_entities = Column(JSON, nullable=False, default=list)
    extraction_confidence = Column(Float, default=1.0, nullable=False)
    evidence_references = Column(JSON, nullable=False, default=list)
    extraction_method = Column(String(64), default="LLM_STRUCTURED", nullable=False)
    extraction_model = Column(String(128), nullable=True)
    prompt_version = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ExtractedDecision(Base):
    __tablename__ = "extracted_decisions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    decision_title = Column(String(512), nullable=False)
    decision_description = Column(Text, nullable=False)
    decision_action = Column(String(64), default="GENERAL", nullable=False, index=True)
    decision_subject = Column(String(512), nullable=False)
    previous_value = Column(String(512), nullable=True)
    proposed_value = Column(String(512), nullable=True)
    resulting_value = Column(String(512), nullable=True)
    stated_status = Column(String(64), default="APPROVED_AS_STATED", nullable=False, index=True)
    mentioned_decision_makers = Column(JSON, nullable=False, default=list)
    mentioned_approvers = Column(JSON, nullable=False, default=list)
    rationale_references = Column(JSON, nullable=False, default=list)
    related_event_ids = Column(JSON, nullable=False, default=list)
    evidence_references = Column(JSON, nullable=False, default=list)
    extraction_confidence = Column(Float, default=1.0, nullable=False)
    extraction_model = Column(String(128), nullable=True)
    prompt_version = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ExtractedEvent(Base):
    __tablename__ = "extracted_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    event_type = Column(String(64), default="OTHER", nullable=False, index=True)
    event_title = Column(String(512), nullable=False)
    event_description = Column(Text, nullable=False)
    participants = Column(JSON, nullable=False, default=list)
    project_references = Column(JSON, nullable=False, default=list)
    event_time = Column(String(128), nullable=True)
    event_time_expression = Column(String(255), nullable=True)
    event_location = Column(String(255), nullable=True)
    event_status = Column(String(64), default="COMPLETED", nullable=False)
    related_decision_ids = Column(JSON, nullable=False, default=list)
    evidence_references = Column(JSON, nullable=False, default=list)
    extraction_confidence = Column(Float, default=1.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ExtractedEntityMention(Base):
    __tablename__ = "extracted_entity_mentions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    original_text = Column(String(255), nullable=False, index=True)
    entity_type = Column(String(64), default="ORGANIZATION", nullable=False, index=True)
    canonical_entity_id = Column(String(64), nullable=True, index=True)
    canonical_entity_type = Column(String(64), nullable=True)
    resolution_status = Column(String(32), default="RESOLVED", nullable=False)
    mention_context = Column(Text, nullable=True)
    evidence_references = Column(JSON, nullable=False, default=list)
    extraction_confidence = Column(Float, default=1.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ExtractedRationale(Base):
    __tablename__ = "extracted_rationales"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    related_decision_id = Column(String(36), nullable=True, index=True)
    rationale_text = Column(Text, nullable=False)
    rationale_type = Column(String(64), default="BUSINESS_JUSTIFICATION", nullable=False, index=True)
    supporting_statement = Column(Text, nullable=False)
    mentioned_constraints = Column(JSON, nullable=False, default=list)
    mentioned_risks = Column(JSON, nullable=False, default=list)
    mentioned_benefits = Column(JSON, nullable=False, default=list)
    evidence_references = Column(JSON, nullable=False, default=list)
    extraction_confidence = Column(Float, default=1.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number = Column(Integer, nullable=True)
    section_title = Column(String(512), nullable=True)
    start_position = Column(Integer, nullable=True)
    end_position = Column(Integer, nullable=True)
    quoted_text = Column(Text, nullable=False)
    evidence_relation = Column(String(32), default="SUPPORTS", nullable=False)
    linked_record_type = Column(String(64), nullable=True, index=True)  # CLAIM, DECISION, EVENT, RATIONALE
    linked_record_id = Column(String(36), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ExtractedRelationship(Base):
    __tablename__ = "extracted_candidate_relationships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    extraction_run_id = Column(
        String(36),
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    source_record_id = Column(String(36), nullable=False, index=True)
    source_record_type = Column(String(64), nullable=False, index=True)
    target_record_id = Column(String(36), nullable=False, index=True)
    target_record_type = Column(String(64), nullable=False, index=True)
    relationship_type = Column(String(64), default="RELATES_TO", nullable=False, index=True)
    evidence_references = Column(JSON, nullable=False, default=list)
    extraction_confidence = Column(Float, default=1.0, nullable=False)
    resolution_status = Column(String(32), default="CANDIDATE", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
