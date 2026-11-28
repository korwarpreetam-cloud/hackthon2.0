import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Set
from sqlalchemy.orm import Session

from backend.app.models.normalization import CanonicalDecision
from backend.app.models.decision_history import DecisionHistory
from backend.app.decisions.enums import DecisionLifecycleStatus, AuthorityValidationOutcome


class InvalidTransitionError(Exception):
    """Raised when an illegal decision state transition is requested."""
    pass


class DecisionLifecycleService:
    """
    Decision Lifecycle State Machine:
    Enforces valid state transitions, rejects unauthorized jumps (e.g. proposal -> implemented),
    and logs immutable history audit events.
    """

    VALID_TRANSITIONS: Dict[DecisionLifecycleStatus, Set[DecisionLifecycleStatus]] = {
        DecisionLifecycleStatus.PROPOSED: {
            DecisionLifecycleStatus.UNDER_REVIEW,
            DecisionLifecycleStatus.REJECTED,
            DecisionLifecycleStatus.SUPERSEDED,
            DecisionLifecycleStatus.APPROVED,  # Allowed when verified approval evidence is submitted
            DecisionLifecycleStatus.CONDITIONALLY_APPROVED,
        },
        DecisionLifecycleStatus.UNDER_REVIEW: {
            DecisionLifecycleStatus.APPROVED,
            DecisionLifecycleStatus.CONDITIONALLY_APPROVED,
            DecisionLifecycleStatus.REJECTED,
            DecisionLifecycleStatus.PROPOSED,
            DecisionLifecycleStatus.SUPERSEDED,
        },
        DecisionLifecycleStatus.APPROVED: {
            DecisionLifecycleStatus.IMPLEMENTED,
            DecisionLifecycleStatus.REVOKED,
            DecisionLifecycleStatus.SUPERSEDED,
            DecisionLifecycleStatus.UNDER_REVIEW,
        },
        DecisionLifecycleStatus.CONDITIONALLY_APPROVED: {
            DecisionLifecycleStatus.APPROVED,
            DecisionLifecycleStatus.IMPLEMENTED,
            DecisionLifecycleStatus.REVOKED,
            DecisionLifecycleStatus.REJECTED,
            DecisionLifecycleStatus.SUPERSEDED,
            DecisionLifecycleStatus.UNDER_REVIEW,
        },
        DecisionLifecycleStatus.IMPLEMENTED: {
            DecisionLifecycleStatus.REVOKED,
            DecisionLifecycleStatus.SUPERSEDED,
            DecisionLifecycleStatus.UNDER_REVIEW,
        },
        DecisionLifecycleStatus.REJECTED: {
            DecisionLifecycleStatus.UNDER_REVIEW,  # Re-opened appeal
            DecisionLifecycleStatus.SUPERSEDED,
            DecisionLifecycleStatus.PROPOSED,
        },
        DecisionLifecycleStatus.REVOKED: {
            DecisionLifecycleStatus.SUPERSEDED,
            DecisionLifecycleStatus.UNDER_REVIEW,  # May be reconsidered under review
            # Never directly jump from REVOKED to IMPLEMENTED or APPROVED!
        },
        DecisionLifecycleStatus.SUPERSEDED: {
            # Terminal state for this decision record
        },
        DecisionLifecycleStatus.UNKNOWN: {
            DecisionLifecycleStatus.PROPOSED,
            DecisionLifecycleStatus.UNDER_REVIEW,
            DecisionLifecycleStatus.APPROVED,
            DecisionLifecycleStatus.REJECTED,
            DecisionLifecycleStatus.SUPERSEDED,
        },
    }

    def __init__(self, db: Session):
        self.db = db

    def validate_transition(
        self,
        current_status: DecisionLifecycleStatus,
        target_status: DecisionLifecycleStatus,
    ) -> bool:
        """Validates if transition from current_status to target_status is permitted."""
        if current_status == target_status:
            return True  # Idempotent no-op

        allowed = self.VALID_TRANSITIONS.get(current_status, set())
        return target_status in allowed

    def execute_transition(
        self,
        decision: CanonicalDecision,
        target_status: DecisionLifecycleStatus,
        transition_reason: str,
        actor_id: Optional[str] = None,
        actor_role: Optional[str] = None,
        authority_status: Optional[str] = None,
        evidence_id: Optional[str] = None,
        source_document_id: Optional[str] = None,
        superseded_by_id: Optional[str] = None,
        metadata_json: Optional[Dict[str, Any]] = None,
        is_initial: bool = False,
    ) -> DecisionHistory:
        """
        Executes and records a state transition.
        Enforces state transition rules, records revocation/supersession dates,
        and logs to decision_history.
        """
        current_status = DecisionLifecycleStatus(decision.decision_status or DecisionLifecycleStatus.PROPOSED.value)

        # 1. State transition validation (skip validation if initial creation)
        if not is_initial and not self.validate_transition(current_status, target_status):
            raise InvalidTransitionError(
                f"Illegal decision state transition: Cannot transition decision {decision.id} "
                f"from '{current_status.value}' to '{target_status.value}'."
            )

        now = datetime.now(timezone.utc)
        prev_status_str = None if is_initial else current_status.value

        # 2. Update decision state
        decision.decision_status = target_status.value
        decision.stated_status = target_status.value

        if authority_status:
            decision.authority_status = authority_status

        if target_status == DecisionLifecycleStatus.REVOKED:
            decision.revocation_date = now

        if target_status == DecisionLifecycleStatus.SUPERSEDED and superseded_by_id:
            decision.superseded_by_id = superseded_by_id

        if target_status == DecisionLifecycleStatus.APPROVED and not decision.effective_date:
            decision.effective_date = now

        # 3. Create immutable audit event in decision_history
        meta = metadata_json or {}
        if superseded_by_id:
            meta["superseded_by_id"] = superseded_by_id

        history_event = DecisionHistory(
            id=str(uuid.uuid4()),
            decision_id=decision.id,
            previous_status=prev_status_str,
            new_status=target_status.value,
            transition_reason=transition_reason,
            actor_id=actor_id,
            actor_role=actor_role,
            authority_status=authority_status or decision.authority_status,
            evidence_id=evidence_id,
            source_document_id=source_document_id or decision.source_document_id,
            created_at=now,
            metadata_json=meta,
        )

        self.db.add(history_event)
        self.db.commit()
        self.db.refresh(decision)
        self.db.refresh(history_event)

        return history_event
