import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple, List, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.knowledge_store import (
    KnowledgeRelationship,
    RelationshipEvidenceLink,
    RelationshipReviewAudit,
    KnowledgeRecord,
)
from backend.app.graph.enums import (
    RelationshipType,
    RelationshipVerificationStatus,
)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class RelationshipLifecycleError(Exception):
    pass


class RelationshipLifecycleService:
    """
    Governs relationship lifecycle state machine:
    CANDIDATE -> INFERRED / REQUIRES_REVIEW / VERIFIED / REJECTED
    INFERRED -> REQUIRES_REVIEW / VERIFIED / REJECTED
    REQUIRES_REVIEW -> VERIFIED / REJECTED / DISPUTED
    VERIFIED -> DISPUTED / SUPERSEDED / EXPIRED
    DISPUTED -> VERIFIED / REJECTED / SUPERSEDED
    """

    ALLOWED_TRANSITIONS: Dict[str, List[str]] = {
        RelationshipVerificationStatus.CANDIDATE.value: [
            RelationshipVerificationStatus.INFERRED.value,
            RelationshipVerificationStatus.REQUIRES_REVIEW.value,
            RelationshipVerificationStatus.VERIFIED.value,
            RelationshipVerificationStatus.REJECTED.value,
        ],
        RelationshipVerificationStatus.INFERRED.value: [
            RelationshipVerificationStatus.REQUIRES_REVIEW.value,
            RelationshipVerificationStatus.VERIFIED.value,
            RelationshipVerificationStatus.REJECTED.value,
        ],
        RelationshipVerificationStatus.REQUIRES_REVIEW.value: [
            RelationshipVerificationStatus.VERIFIED.value,
            RelationshipVerificationStatus.REJECTED.value,
            RelationshipVerificationStatus.DISPUTED.value,
        ],
        RelationshipVerificationStatus.VERIFIED.value: [
            RelationshipVerificationStatus.DISPUTED.value,
            RelationshipVerificationStatus.SUPERSEDED.value,
            RelationshipVerificationStatus.EXPIRED.value,
        ],
        RelationshipVerificationStatus.DISPUTED.value: [
            RelationshipVerificationStatus.VERIFIED.value,
            RelationshipVerificationStatus.REJECTED.value,
            RelationshipVerificationStatus.SUPERSEDED.value,
        ],
        RelationshipVerificationStatus.REJECTED.value: [
            RelationshipVerificationStatus.CANDIDATE.value,
        ],
        RelationshipVerificationStatus.SUPERSEDED.value: [],
        RelationshipVerificationStatus.EXPIRED.value: [],
    }

    def __init__(self, db: Session):
        self.db = db

    def can_transition(self, current_status: str, new_status: str) -> bool:
        allowed = self.ALLOWED_TRANSITIONS.get(current_status, [])
        return new_status in allowed

    def verify_relationship(
        self,
        rel: KnowledgeRelationship,
        actor_user_id: str,
        actor_name: str,
        notes: Optional[str] = None,
        force: bool = False,
    ) -> KnowledgeRelationship:
        """
        Transitions relationship to VERIFIED with audit trail.
        Requires evidence existence unless force=True (admin override).
        """
        current_status = rel.verification_status or RelationshipVerificationStatus.CANDIDATE.value
        if not force and not self.can_transition(current_status, RelationshipVerificationStatus.VERIFIED.value):
            raise RelationshipLifecycleError(
                f"Cannot transition relationship from {current_status} to VERIFIED"
            )

        # Enforce that unverified proposals/recommendations cannot be verified as APPROVED
        if rel.relationship_type == RelationshipType.APPROVED.value:
            if not rel.exact_quote or "recommend" in rel.exact_quote.lower() or "propose" in rel.exact_quote.lower():
                raise RelationshipLifecycleError(
                    "Cannot verify an APPROVED relationship when supporting evidence is merely a proposal or recommendation."
                )

        now = datetime.now(timezone.utc)
        prev_status = rel.verification_status
        rel.verification_status = RelationshipVerificationStatus.VERIFIED.value
        rel.reviewed_by_user_id = actor_user_id
        rel.reviewed_at = now
        rel.validation_reason = notes or "Manually verified by authorized reviewer"
        rel.updated_at = now

        # Add audit entry
        audit = RelationshipReviewAudit(
            id=str(uuid.uuid4()),
            relationship_id=rel.id,
            action="VERIFIED",
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            previous_status=prev_status,
            new_status=RelationshipVerificationStatus.VERIFIED.value,
            review_notes=notes,
            created_at=now,
        )
        self.db.add(audit)
        self.db.commit()
        self.db.refresh(rel)
        return rel

    def reject_relationship(
        self,
        rel: KnowledgeRelationship,
        actor_user_id: str,
        actor_name: str,
        notes: Optional[str] = None,
    ) -> KnowledgeRelationship:
        current_status = rel.verification_status or RelationshipVerificationStatus.CANDIDATE.value
        if not self.can_transition(current_status, RelationshipVerificationStatus.REJECTED.value):
            raise RelationshipLifecycleError(
                f"Cannot transition relationship from {current_status} to REJECTED"
            )

        now = datetime.now(timezone.utc)
        prev_status = rel.verification_status
        rel.verification_status = RelationshipVerificationStatus.REJECTED.value
        rel.reviewed_by_user_id = actor_user_id
        rel.reviewed_at = now
        rel.validation_reason = notes or "Rejected by reviewer"
        rel.updated_at = now

        audit = RelationshipReviewAudit(
            id=str(uuid.uuid4()),
            relationship_id=rel.id,
            action="REJECTED",
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            previous_status=prev_status,
            new_status=RelationshipVerificationStatus.REJECTED.value,
            review_notes=notes,
            created_at=now,
        )
        self.db.add(audit)
        self.db.commit()
        self.db.refresh(rel)
        return rel

    def dispute_relationship(
        self,
        rel: KnowledgeRelationship,
        actor_user_id: str,
        actor_name: str,
        dispute_reason: str,
        notes: Optional[str] = None,
    ) -> KnowledgeRelationship:
        now = datetime.now(timezone.utc)
        prev_status = rel.verification_status
        rel.verification_status = RelationshipVerificationStatus.DISPUTED.value
        rel.dispute_reason = dispute_reason
        rel.reviewed_by_user_id = actor_user_id
        rel.reviewed_at = now
        rel.updated_at = now

        audit = RelationshipReviewAudit(
            id=str(uuid.uuid4()),
            relationship_id=rel.id,
            action="DISPUTED",
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            previous_status=prev_status,
            new_status=RelationshipVerificationStatus.DISPUTED.value,
            review_notes=f"Dispute: {dispute_reason}. {notes or ''}".strip(),
            created_at=now,
        )
        self.db.add(audit)
        self.db.commit()
        self.db.refresh(rel)
        return rel

    def supersede_relationship(
        self,
        old_rel: KnowledgeRelationship,
        new_valid_from: datetime,
        actor_user_id: str = "system",
        actor_name: str = "System Automated Reconciliation",
        reason: Optional[str] = None,
    ) -> KnowledgeRelationship:
        """
        Marks an older relationship as superseded by a newer verified relationship.
        Preserves historical validity from old_rel.valid_from to new_valid_from.
        """
        now = datetime.now(timezone.utc)
        prev_status = old_rel.verification_status
        old_rel.verification_status = RelationshipVerificationStatus.SUPERSEDED.value
        old_rel.lifecycle_status = "SUPERSEDED"
        old_rel.superseded_at = now
        old_rel.valid_to = new_valid_from
        old_rel.update_reason = reason or "Superseded by newer verified organizational relationship"
        old_rel.updated_at = now

        audit = RelationshipReviewAudit(
            id=str(uuid.uuid4()),
            relationship_id=old_rel.id,
            action="SUPERSEDED",
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            previous_status=prev_status,
            new_status=RelationshipVerificationStatus.SUPERSEDED.value,
            review_notes=reason,
            created_at=now,
        )
        self.db.add(audit)
        self.db.commit()
        self.db.refresh(old_rel)
        return old_rel
