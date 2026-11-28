from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeRecordVersion
from backend.app.knowledge_store.enums import KnowledgeLifecycleStatus


class TemporalKnowledgeService:
    """
    Manages bitemporal organizational knowledge:
    - Valid Time: When the statement was true/applicable in the organization (effective_from -> effective_to).
    - Transaction Time: When the system recorded or updated the record (recorded_at).
    Supports point-in-time historical queries and timeline reconstructions.
    """

    def __init__(self, db: Session):
        self.db = db

    def query_as_of(
        self,
        valid_at: datetime,
        recorded_before: Optional[datetime] = None,
        record_type: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> List[KnowledgeRecord]:
        """
        Retrieves knowledge records that were valid at `valid_at` and
        known to the system as of `recorded_before` (bitemporal slice).
        """
        filters = [
            # Valid time condition: (effective_from IS NULL OR effective_from <= valid_at)
            # AND (effective_to IS NULL OR effective_to >= valid_at)
            or_(
                KnowledgeRecord.effective_from.is_(None),
                KnowledgeRecord.effective_from <= valid_at,
            ),
            or_(
                KnowledgeRecord.effective_to.is_(None),
                KnowledgeRecord.effective_to >= valid_at,
            ),
        ]

        if recorded_before is not None:
            filters.append(KnowledgeRecord.recorded_at <= recorded_before)

        if record_type:
            filters.append(KnowledgeRecord.record_type == record_type)

        if project_id:
            filters.append(KnowledgeRecord.project_id == project_id)

        # Exclude purged/archived records from general active historical view unless requested
        filters.append(KnowledgeRecord.lifecycle_status != KnowledgeLifecycleStatus.ARCHIVED.value)

        return self.db.query(KnowledgeRecord).filter(and_(*filters)).all()

    def get_record_version_history(self, record_id: str) -> List[KnowledgeRecordVersion]:
        """Retrieves chronological snapshot versions for a knowledge record."""
        return (
            self.db.query(KnowledgeRecordVersion)
            .filter(KnowledgeRecordVersion.knowledge_record_id == record_id)
            .order_by(KnowledgeRecordVersion.version_number.asc())
            .all()
        )
