from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from backend.app.models.temporal import TemporalFact
from backend.app.temporal.schemas import (
    TemporalFactDTO,
    BitemporalQueryResponse,
    HistoricalComparisonItemDTO,
    HistoricalComparisonResponse,
    TimelineEventDTO,
)
from backend.app.temporal.enums import (
    TemporalFactStatus,
    TemporalChangeType,
    TemporalComparisonMode,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TemporalQueryEngine:
    """
    Core Bitemporal Query Engine:
    Maintains rigorous mathematical separation between:
    - Valid Time: [valid_from, valid_to) — when reality held true in the organization.
    - Transaction Time: [recorded_at, superseded_at) — when the system recorded/believed the fact.
    Enforces half-open interval semantics [from, to) to prevent overlapping boundary ambiguities.
    """

    CLASSIFICATION_RANKS = {
        "PUBLIC": 0,
        "INTERNAL": 1,
        "CONFIDENTIAL": 2,
        "RESTRICTED": 3,
    }

    ROLE_CLASSIFICATION_MAP = {
        "VIEWER": "INTERNAL",
        "DEVELOPER": "INTERNAL",
        "MANAGER": "CONFIDENTIAL",
        "ADMIN": "RESTRICTED",
        "LEADERSHIP": "RESTRICTED",
    }

    def __init__(self, db: Session):
        self.db = db

    def _resolve_max_classification(self, caller_role: Optional[str]) -> str:
        from backend.app.security.permission_engine import ROLE_CLEARANCE_MAP
        level = ROLE_CLEARANCE_MAP.get((caller_role or "EMPLOYEE").upper(), 2)
        for cls, rank in self.CLASSIFICATION_RANKS.items():
            if rank == level:
                return cls
        return "INTERNAL"

    def _apply_classification_filter(self, query, caller_role: Optional[str]):
        from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService
        allowed = KnowledgeAccessService(self.db).get_allowed_classifications(caller_role or "EMPLOYEE")
        return query.filter(TemporalFact.classification.in_(allowed))

    def query_current_state(
        self,
        subject_entity_id: Optional[str] = None,
        subject_type: Optional[str] = None,
        predicate: Optional[str] = None,
        caller_role: Optional[str] = "DEVELOPER",
        limit: int = 100,
        offset: int = 0,
    ) -> List[TemporalFact]:
        """
        Returns facts that are currently valid in reality AND currently believed by the system:
        valid_from <= now < valid_to AND recorded_at <= now AND superseded_at IS NULL.
        """
        now = utc_now()
        return self.query_bitemporal(
            valid_at=now,
            known_at=now,
            subject_entity_id=subject_entity_id,
            subject_type=subject_type,
            predicate=predicate,
            caller_role=caller_role,
            limit=limit,
            offset=offset,
        )

    def query_valid_time(
        self,
        valid_at: datetime,
        subject_entity_id: Optional[str] = None,
        subject_type: Optional[str] = None,
        predicate: Optional[str] = None,
        caller_role: Optional[str] = "DEVELOPER",
        limit: int = 100,
        offset: int = 0,
    ) -> List[TemporalFact]:
        """
        Returns facts that were valid in the real world at `valid_at`, based on the
        current state of the system's recorded knowledge (superseded_at IS NULL):
        valid_from <= valid_at < valid_to AND superseded_at IS NULL.
        """
        filters = [
            TemporalFact.valid_from <= valid_at,
            or_(
                TemporalFact.valid_to.is_(None),
                TemporalFact.valid_to > valid_at,
            ),
            TemporalFact.superseded_at.is_(None),
        ]

        if subject_entity_id:
            from backend.app.models.context import Project
            prj = self.db.query(Project).filter(or_(Project.id == subject_entity_id, Project.project_code == subject_entity_id.upper())).first()
            if prj:
                filters.append(TemporalFact.subject_entity_id.in_([prj.id, prj.project_code]))
            else:
                filters.append(TemporalFact.subject_entity_id == subject_entity_id)
        if subject_type:
            filters.append(TemporalFact.subject_type == subject_type.upper())
        if predicate:
            filters.append(TemporalFact.predicate == predicate)

        query = self.db.query(TemporalFact).filter(and_(*filters))
        query = self._apply_classification_filter(query, caller_role)
        return query.order_by(TemporalFact.valid_from.desc()).offset(offset).limit(limit).all()

    def query_transaction_time(
        self,
        known_at: datetime,
        subject_entity_id: Optional[str] = None,
        subject_type: Optional[str] = None,
        predicate: Optional[str] = None,
        caller_role: Optional[str] = "DEVELOPER",
        limit: int = 100,
        offset: int = 0,
    ) -> List[TemporalFact]:
        """
        Returns what the system believed as of `known_at` (regardless of valid-time period):
        recorded_at <= known_at < superseded_at (or superseded_at > known_at).
        """
        filters = [
            TemporalFact.recorded_at <= known_at,
            or_(
                TemporalFact.superseded_at.is_(None),
                TemporalFact.superseded_at > known_at,
            ),
        ]

        if subject_entity_id:
            from backend.app.models.context import Project
            prj = self.db.query(Project).filter(or_(Project.id == subject_entity_id, Project.project_code == subject_entity_id.upper())).first()
            if prj:
                filters.append(TemporalFact.subject_entity_id.in_([prj.id, prj.project_code]))
            else:
                filters.append(TemporalFact.subject_entity_id == subject_entity_id)
        if subject_type:
            filters.append(TemporalFact.subject_type == subject_type.upper())
        if predicate:
            filters.append(TemporalFact.predicate == predicate)

        query = self.db.query(TemporalFact).filter(and_(*filters))
        query = self._apply_classification_filter(query, caller_role)
        return query.order_by(TemporalFact.recorded_at.desc()).offset(offset).limit(limit).all()

    def query_bitemporal(
        self,
        valid_at: Optional[datetime] = None,
        known_at: Optional[datetime] = None,
        subject_entity_id: Optional[str] = None,
        subject_type: Optional[str] = None,
        predicate: Optional[str] = None,
        caller_role: Optional[str] = "DEVELOPER",
        limit: int = 100,
        offset: int = 0,
    ) -> List[TemporalFact]:
        """
        Core bitemporal point-in-time retrieval.
        Answers: "What did the system know at `known_at` about what was true at `valid_at`?"
        Uses half-open intervals [valid_from, valid_to) and [recorded_at, superseded_at).
        """
        filters = []

        if valid_at is not None:
            filters.append(TemporalFact.valid_from <= valid_at)
            filters.append(
                or_(
                    TemporalFact.valid_to.is_(None),
                    TemporalFact.valid_to > valid_at,
                )
            )

        if known_at is not None:
            filters.append(TemporalFact.recorded_at <= known_at)
            filters.append(
                or_(
                    TemporalFact.superseded_at.is_(None),
                    TemporalFact.superseded_at > known_at,
                )
            )
        else:
            # If no known_at specified, take currently active knowledge
            filters.append(TemporalFact.superseded_at.is_(None))

        if subject_entity_id:
            from backend.app.models.context import Project
            prj = self.db.query(Project).filter(or_(Project.id == subject_entity_id, Project.project_code == subject_entity_id.upper())).first()
            if prj:
                filters.append(TemporalFact.subject_entity_id.in_([prj.id, prj.project_code]))
            else:
                filters.append(TemporalFact.subject_entity_id == subject_entity_id)
        if subject_type:
            filters.append(TemporalFact.subject_type == subject_type.upper())
        if predicate:
            filters.append(TemporalFact.predicate == predicate)

        query = self.db.query(TemporalFact).filter(and_(*filters))
        query = self._apply_classification_filter(query, caller_role)
        return (
            query.order_by(TemporalFact.valid_from.desc(), TemporalFact.recorded_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def compare_dates(
        self,
        date_a: datetime,
        date_b: datetime,
        mode: TemporalComparisonMode = TemporalComparisonMode.VALID_TIME,
        known_at: Optional[datetime] = None,
        subject_entity_id: Optional[str] = None,
        subject_type: Optional[str] = None,
        caller_role: Optional[str] = "DEVELOPER",
    ) -> HistoricalComparisonResponse:
        """
        Compares organizational state between date_a and date_b.
        Supports:
        - VALID_TIME comparison: what changed in the organization between date_a and date_b.
        - TRANSACTION_TIME comparison: what the system learned/recorded between date_a and date_b.
        """
        if mode == TemporalComparisonMode.VALID_TIME:
            facts_a = self.query_bitemporal(
                valid_at=date_a,
                known_at=known_at,
                subject_entity_id=subject_entity_id,
                subject_type=subject_type,
                caller_role=caller_role,
                limit=1000,
            )
            facts_b = self.query_bitemporal(
                valid_at=date_b,
                known_at=known_at,
                subject_entity_id=subject_entity_id,
                subject_type=subject_type,
                caller_role=caller_role,
                limit=1000,
            )
        elif mode == TemporalComparisonMode.TRANSACTION_TIME:
            facts_a = self.query_transaction_time(
                known_at=date_a,
                subject_entity_id=subject_entity_id,
                subject_type=subject_type,
                caller_role=caller_role,
                limit=1000,
            )
            facts_b = self.query_transaction_time(
                known_at=date_b,
                subject_entity_id=subject_entity_id,
                subject_type=subject_type,
                caller_role=caller_role,
                limit=1000,
            )
        else:
            facts_a = self.query_bitemporal(
                valid_at=date_a,
                known_at=known_at or date_a,
                subject_entity_id=subject_entity_id,
                subject_type=subject_type,
                caller_role=caller_role,
                limit=1000,
            )
            facts_b = self.query_bitemporal(
                valid_at=date_b,
                known_at=known_at or date_b,
                subject_entity_id=subject_entity_id,
                subject_type=subject_type,
                caller_role=caller_role,
                limit=1000,
            )

        # Map facts by (subject_entity_id, predicate)
        map_a: Dict[Tuple[str, str], TemporalFact] = {
            (f.subject_entity_id, f.predicate): f for f in facts_a
        }
        map_b: Dict[Tuple[str, str], TemporalFact] = {
            (f.subject_entity_id, f.predicate): f for f in facts_b
        }

        all_keys = set(map_a.keys()).union(set(map_b.keys()))
        changes: List[HistoricalComparisonItemDTO] = []

        for key in sorted(all_keys):
            subj_id, pred = key
            f_a = map_a.get(key)
            f_b = map_b.get(key)

            if f_a is None and f_b is not None:
                changes.append(
                    HistoricalComparisonItemDTO(
                        subject_entity_id=subj_id,
                        subject_type=f_b.subject_type,
                        predicate=pred,
                        previous_value=None,
                        new_value=f_b.object_value,
                        diff_type="ADDED",
                        change_date=f_b.valid_from if mode == TemporalComparisonMode.VALID_TIME else f_b.recorded_at,
                        change_reason=f_b.change_reason or "New fact effective in period",
                        is_retroactive=f_b.is_retroactive,
                        source_document_id=f_b.source_document_id,
                        evidence_quote=f_b.metadata_json.get("quoted_text"),
                    )
                )
            elif f_a is not None and f_b is None:
                changes.append(
                    HistoricalComparisonItemDTO(
                        subject_entity_id=subj_id,
                        subject_type=f_a.subject_type,
                        predicate=pred,
                        previous_value=f_a.object_value,
                        new_value=None,
                        diff_type="REMOVED",
                        change_date=f_a.valid_to if mode == TemporalComparisonMode.VALID_TIME else f_a.superseded_at,
                        change_reason=f_a.change_reason or "Fact expired or superseded in period",
                        is_retroactive=f_a.is_retroactive,
                        source_document_id=f_a.source_document_id,
                        evidence_quote=f_a.metadata_json.get("quoted_text"),
                    )
                )
            elif f_a is not None and f_b is not None:
                if f_a.object_value != f_b.object_value:
                    changes.append(
                        HistoricalComparisonItemDTO(
                            subject_entity_id=subj_id,
                            subject_type=f_b.subject_type,
                            predicate=pred,
                            previous_value=f_a.object_value,
                            new_value=f_b.object_value,
                            diff_type="CHANGED",
                            change_date=f_b.valid_from if mode == TemporalComparisonMode.VALID_TIME else f_b.recorded_at,
                            change_reason=f_b.change_reason or "Value updated across temporal boundary",
                            is_retroactive=f_b.is_retroactive,
                            source_document_id=f_b.source_document_id,
                            evidence_quote=f_b.metadata_json.get("quoted_text"),
                        )
                    )

        summary = f"Detected {len(changes)} state transitions between {date_a.date()} and {date_b.date()} ({mode.value} mode)."
        return HistoricalComparisonResponse(
            date_a=date_a,
            date_b=date_b,
            mode=mode.value,
            known_at=known_at,
            total_changes=len(changes),
            changes=changes,
            summary=summary,
        )

    def get_subject_timeline(
        self,
        subject_entity_id: str,
        caller_role: Optional[str] = "DEVELOPER",
    ) -> List[TimelineEventDTO]:
        """
        Constructs a complete chronological timeline for an entity, showing both
        Event/Valid Time and System Recording/Transaction Time.
        """
        from backend.app.models.context import Project
        prj = self.db.query(Project).filter(or_(Project.id == subject_entity_id, Project.project_code == subject_entity_id.upper())).first()
        target_ids = [subject_entity_id]
        if prj:
            target_ids.extend([prj.id, prj.project_code])

        query = (
            self.db.query(TemporalFact)
            .filter(TemporalFact.subject_entity_id.in_(target_ids))
        )
        query = self._apply_classification_filter(query, caller_role)
        facts = query.order_by(TemporalFact.valid_from.asc(), TemporalFact.recorded_at.asc()).all()

        timeline: List[TimelineEventDTO] = []
        for f in facts:
            timeline.append(
                TimelineEventDTO(
                    id=f.id,
                    event_timestamp=f.valid_from,
                    recorded_timestamp=f.recorded_at,
                    subject_entity_id=f.subject_entity_id,
                    subject_type=f.subject_type,
                    event_type=f.change_type,
                    title=f"{f.predicate.replace('_', ' ').capitalize()}: {f.object_value}",
                    description=f"{f.change_reason or 'Temporal fact recorded.'} (Status: {f.status})",
                    new_value=f.object_value,
                    change_reason=f.change_reason,
                    is_retroactive=f.is_retroactive,
                    source_document_id=f.source_document_id,
                    evidence_id=f.source_evidence_id,
                    verification_status=f.validation_status,
                )
            )
        return timeline
