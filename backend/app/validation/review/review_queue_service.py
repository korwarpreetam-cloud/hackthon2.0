import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.validation import HumanReviewTask
from backend.app.validation.enums import HumanReviewStatus
from backend.app.validation.schemas import HumanReviewTaskRecord


class ReviewQueueService:
    """
    Manages human review and escalation tasks.
    Enables creating, assigning, resolving, and escalating cases that require human intervention.
    """

    def __init__(self, db: Session):
        self.db = db

    def create_review_task(
        self,
        target_record_id: str,
        target_record_type: str,
        reason: str,
        priority: str = "MEDIUM",
        validation_run_id: Optional[str] = None,
    ) -> HumanReviewTask:
        # Avoid duplicate pending tasks for the exact same record
        existing = (
            self.db.query(HumanReviewTask)
            .filter(
                HumanReviewTask.target_record_id == target_record_id,
                HumanReviewTask.status.in_(["PENDING", "IN_REVIEW"]),
            )
            .first()
        )
        if existing:
            return existing

        task = HumanReviewTask(
            id=f"rev_{uuid.uuid4().hex[:12]}",
            validation_run_id=validation_run_id,
            target_record_id=target_record_id,
            target_record_type=target_record_type,
            reason=reason,
            priority=priority,
            status=HumanReviewStatus.PENDING.value,
        )
        self.db.add(task)
        self.db.flush()
        return task

    def assign_task(self, review_id: str, reviewer_id: str) -> Optional[HumanReviewTask]:
        task = self.db.query(HumanReviewTask).filter(HumanReviewTask.id == review_id).first()
        if not task:
            return None
        task.assigned_to = reviewer_id
        task.status = HumanReviewStatus.IN_REVIEW.value
        self.db.commit()
        return task

    def resolve_task(
        self,
        review_id: str,
        resolution_decision: str,
        comments: Optional[str] = None,
    ) -> Optional[HumanReviewTask]:
        task = self.db.query(HumanReviewTask).filter(HumanReviewTask.id == review_id).first()
        if not task:
            return None
        task.resolution_decision = resolution_decision
        task.reviewer_comments = comments
        task.status = HumanReviewStatus.RESOLVED.value
        task.resolved_at = datetime.now(timezone.utc)
        self.db.commit()
        return task

    def escalate_task(self, review_id: str, reason: str) -> Optional[HumanReviewTask]:
        task = self.db.query(HumanReviewTask).filter(HumanReviewTask.id == review_id).first()
        if not task:
            return None
        task.priority = "HIGH"
        task.status = HumanReviewStatus.ESCALATED.value
        task.reason = f"{task.reason} | Escalation: {reason}"
        self.db.commit()
        return task
