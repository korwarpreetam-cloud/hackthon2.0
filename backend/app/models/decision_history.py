import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Text,
    DateTime,
    JSON,
    Index,
)
from backend.app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DecisionHistory(Base):
    __tablename__ = "decision_history"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    decision_id = Column(String(64), nullable=False, index=True)
    previous_status = Column(String(64), nullable=True)
    new_status = Column(String(64), nullable=False, index=True)
    transition_reason = Column(Text, nullable=False)
    actor_id = Column(String(64), nullable=True)
    actor_role = Column(String(64), nullable=True)
    authority_status = Column(String(64), nullable=True)
    evidence_id = Column(String(64), nullable=True)
    source_document_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_decision_history_dec_created", "decision_id", "created_at"),
    )
