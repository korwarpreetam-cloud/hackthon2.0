import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.app.models.normalization import (
    CanonicalEvent,
    EventGroupMember,
)
from backend.app.normalization.enums import EventResolutionStatus
from backend.app.normalization.common import normalize_text, compute_string_similarity
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager


class EventNormalizer:
    """
    Standardizes events across documents, parses dates and milestones,
    and deduplicates recurring event mentions while keeping provenance links.
    """

    def __init__(self, db: Session, provenance_mgr: Optional[ProvenanceManager] = None):
        self.db = db
        self.provenance_mgr = provenance_mgr or ProvenanceManager(db)

    def normalize_event(
        self,
        event_description: str,
        title: Optional[str] = None,
        event_type: str = "MILESTONE",
        occurred_date: Optional[datetime] = None,
        temporal_anchor: Optional[str] = None,
        primary_entity_id: Optional[str] = None,
        document_id: str = "",
        extracted_event_id: Optional[str] = None,
        chunk_id: Optional[str] = None,
        source_id: Optional[str] = None,
        raw_quote: Optional[str] = None,
        char_start: Optional[int] = None,
        char_end: Optional[int] = None,
        classification: str = "INTERNAL",
    ) -> Tuple[CanonicalEvent, bool]:
        eff_title = title or event_description[:60].strip()
        norm_title = normalize_text(eff_title)

        existing_events = self.db.query(CanonicalEvent).filter(
            CanonicalEvent.event_type == event_type
        ).all()

        for ev in existing_events:
            if compute_string_similarity(norm_title, ev.title) >= 0.85:
                # Same anchor or date
                if not temporal_anchor or not ev.temporal_anchor or normalize_text(temporal_anchor) == normalize_text(ev.temporal_anchor):
                    if extracted_event_id:
                        self.db.add(EventGroupMember(
                            canonical_event_id=ev.id,
                            extracted_event_id=extracted_event_id,
                            document_id=document_id,
                            is_primary=False,
                        ))
                    self.provenance_mgr.record_provenance(
                        target_id=ev.id,
                        target_type="EVENT",
                        document_id=document_id,
                        chunk_id=chunk_id,
                        source_id=source_id,
                        raw_quote=raw_quote,
                        char_start=char_start,
                        char_end=char_end,
                    )
                    return ev, False

        new_event = CanonicalEvent(
            id=f"event_{uuid.uuid4().hex[:12]}",
            title=eff_title,
            canonical_description=event_description,
            event_type=event_type,
            occurred_date=occurred_date,
            temporal_anchor=temporal_anchor,
            primary_entity_id=primary_entity_id,
            resolution_status=EventResolutionStatus.CANONICAL.value,
            classification=classification,
        )
        self.db.add(new_event)
        self.db.flush()

        if extracted_event_id:
            self.db.add(EventGroupMember(
                canonical_event_id=new_event.id,
                extracted_event_id=extracted_event_id,
                document_id=document_id,
                is_primary=True,
            ))

        self.provenance_mgr.record_provenance(
            target_id=new_event.id,
            target_type="EVENT",
            document_id=document_id,
            chunk_id=chunk_id,
            source_id=source_id,
            raw_quote=raw_quote,
            char_start=char_start,
            char_end=char_end,
        )

        return new_event, True
