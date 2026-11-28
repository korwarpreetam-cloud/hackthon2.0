import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    DateTime,
    JSON,
    Index,
)
from backend.app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    owner_user_id = Column(String(100), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    query_text = Column(String(1000), nullable=False)
    search_mode = Column(String(50), default="HYBRID", nullable=False)
    filters = Column(JSON, default=dict, nullable=False)
    sharing_scope = Column(String(50), default="PRIVATE", nullable=False, index=True)  # "PRIVATE", "ORGANIZATION"
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
