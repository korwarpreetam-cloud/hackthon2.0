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


class TemporalFact(Base):
    """
    Represents an atomic, bitemporal organizational fact.
    Enforces distinct Valid Time [valid_from, valid_to) and
    Transaction Time [recorded_at, superseded_at) half-open intervals.
    """
    __tablename__ = "temporal_facts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    stable_fact_id = Column(String(64), nullable=False, index=True)
    subject_entity_id = Column(String(64), nullable=False, index=True)
    subject_type = Column(String(32), nullable=False, index=True)  # PROJECT, DECISION, EMPLOYEE, CLAIM, RELATIONSHIP
    predicate = Column(String(128), nullable=False, index=True)  # e.g. "budget", "owner", "status", "decision_status"
    object_value = Column(Text, nullable=False)
    numeric_value = Column(Float, nullable=True)
    unit = Column(String(32), nullable=True)

    # Valid Time [valid_from, valid_to) - Half-open interval
    valid_from = Column(DateTime(timezone=True), nullable=False, index=True)
    valid_to = Column(DateTime(timezone=True), nullable=True, index=True)

    # Transaction Time [recorded_at, superseded_at) - Half-open interval
    recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    superseded_at = Column(DateTime(timezone=True), nullable=True, index=True)

    # Status and change lifecycle
    status = Column(String(32), default="TEMPORALLY_VALID", nullable=False, index=True)
    change_type = Column(String(32), default="INITIAL_ASSERTION", nullable=False, index=True)
    change_reason = Column(Text, nullable=True)
    is_retroactive = Column(Boolean, default=False, nullable=False)

    # Provenance and source evidence
    source_document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_evidence_id = Column(String(64), nullable=True, index=True)
    source_chunk_id = Column(String(36), nullable=True)
    source_document_version = Column(Integer, nullable=True)
    source_document_date = Column(DateTime(timezone=True), nullable=True)

    # Validation and governance
    validation_status = Column(String(32), default="SUPPORTED", nullable=False, index=True)
    confidence_score = Column(Float, default=1.0, nullable=False)
    classification = Column(String(32), default="INTERNAL", nullable=False, index=True)
    created_by = Column(String(64), default="system", nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationship to source document
    document = relationship("Document")

    __table_args__ = (
        Index("ix_temporal_fact_subject_predicate", "subject_entity_id", "predicate"),
        Index("ix_temporal_fact_valid_range", "valid_from", "valid_to"),
        Index("ix_temporal_fact_transaction_range", "recorded_at", "superseded_at"),
        Index("ix_temporal_fact_bitemporal_lookup", "subject_entity_id", "valid_from", "recorded_at"),
    )
