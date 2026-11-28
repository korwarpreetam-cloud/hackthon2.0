from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from backend.app.models.knowledge_store import KnowledgeRelationship, KnowledgeRecord
from backend.app.graph.enums import RelationshipType, RelationshipVerificationStatus


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class RelationshipContradictionResult:
    def __init__(
        self,
        has_conflict: bool,
        is_genuine_contradiction: bool,
        is_historical_change: bool,
        conflicting_relationship_id: Optional[str] = None,
        explanation: str = "",
    ):
        self.has_conflict = has_conflict
        self.is_genuine_contradiction = is_genuine_contradiction
        self.is_historical_change = is_historical_change
        self.conflicting_relationship_id = conflicting_relationship_id
        self.explanation = explanation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "has_conflict": self.has_conflict,
            "is_genuine_contradiction": self.is_genuine_contradiction,
            "is_historical_change": self.is_historical_change,
            "conflicting_relationship_id": self.conflicting_relationship_id,
            "explanation": self.explanation,
        }


class RelationshipContradictionDetector:
    """
    Distinguishes historical relationship changes from genuine contradictions.
    Example:
    Alex owns Project Alpha (Jan-Mar).
    Priya owns Project Alpha (Apr-present).
    -> Historical change, NOT a contradiction.

    Alex owns Project Alpha (Jan-present).
    Priya owns Project Alpha (Jan-present).
    -> Overlapping exclusive intervals: genuine conflict / contradiction.
    """

    EXCLUSIVE_RELATIONSHIPS = [
        RelationshipType.OWNS.value,
        RelationshipType.SUPERSEDES.value,
        RelationshipType.REVERSES.value,
    ]

    def __init__(self, db: Session):
        self.db = db

    def check_conflicts(
        self,
        relationship: KnowledgeRelationship,
    ) -> RelationshipContradictionResult:
        rel_type = relationship.relationship_type
        if rel_type not in self.EXCLUSIVE_RELATIONSHIPS:
            return RelationshipContradictionResult(
                has_conflict=False,
                is_genuine_contradiction=False,
                is_historical_change=False,
                explanation="Relationship type permits concurrent coexistence.",
            )

        # For exclusive relationships like OWNS:
        # Check if there are other relationships with the same target (e.g. Project) and same type
        existing_rels = (
            self.db.query(KnowledgeRelationship)
            .filter(
                KnowledgeRelationship.id != relationship.id,
                KnowledgeRelationship.target_record_id == relationship.target_record_id,
                KnowledgeRelationship.relationship_type == rel_type,
                KnowledgeRelationship.verification_status.in_([
                    RelationshipVerificationStatus.VERIFIED.value,
                    RelationshipVerificationStatus.CANDIDATE.value,
                    RelationshipVerificationStatus.DISPUTED.value,
                ]),
            )
            .all()
        )

        curr_v_from = ensure_utc(relationship.valid_from) or ensure_utc(relationship.created_at)
        curr_v_to = ensure_utc(relationship.valid_to)

        for other in existing_rels:
            if other.source_record_id == relationship.source_record_id:
                # Same subject and target, check if duplicate
                continue

            other_v_from = ensure_utc(other.valid_from) or ensure_utc(other.created_at)
            other_v_to = ensure_utc(other.valid_to)

            # Check for temporal overlap
            overlaps = True
            if curr_v_to and other_v_from and curr_v_to <= other_v_from:
                overlaps = False
            elif other_v_to and curr_v_from and other_v_to <= curr_v_from:
                overlaps = False

            if not overlaps:
                # Sequential intervals: Historical succession / change
                return RelationshipContradictionResult(
                    has_conflict=True,
                    is_genuine_contradiction=False,
                    is_historical_change=True,
                    conflicting_relationship_id=other.id,
                    explanation=(
                        f"Temporal separation detected: other relationship {other.id} is valid "
                        f"({other_v_from} to {other_v_to}), while this relationship is valid "
                        f"({curr_v_from} to {curr_v_to}). This represents historical change, not a contradiction."
                    ),
                )
            else:
                # Overlapping intervals for single-occupant relationship: Genuine contradiction!
                return RelationshipContradictionResult(
                    has_conflict=True,
                    is_genuine_contradiction=True,
                    is_historical_change=False,
                    conflicting_relationship_id=other.id,
                    explanation=(
                        f"Conflicting exclusive relationship detected: {other.id} and {relationship.id} "
                        f"both assert {rel_type} over the same entity with overlapping validity intervals."
                    ),
                )

        return RelationshipContradictionResult(
            has_conflict=False,
            is_genuine_contradiction=False,
            is_historical_change=False,
            explanation="No conflicting relationships detected.",
        )
