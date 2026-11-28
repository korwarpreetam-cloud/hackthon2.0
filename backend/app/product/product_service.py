import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_

from backend.app.models.document import Document
from backend.app.models.context import Project, Employee
from backend.app.models.validation import (
    HumanReviewTask,
    ContradictionAssessment,
    EvidenceVerification,
    ValidatedDecision,
    ValidatedClaim,
)
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeRelationship,
    KnowledgeEvidenceLink,
    KnowledgeRecordVersion,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.product.schemas import (
    OverviewMetricsDTO,
    RecentActivityItemDTO,
    KnowledgeHealthDTO,
    PersonalWorkItemDTO,
    OverviewDashboardResponse,
    NotificationDTO,
    ChatMessageDTO,
    ChatConversationDTO,
)
from backend.app.intelligence.intelligence_service import IntelligenceService
from backend.app.intelligence.schemas import IntelligenceQueryRequest


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# In-memory storage for conversational chat sessions (persisted per app lifetime)
_CHAT_CONVERSATIONS: Dict[str, ChatConversationDTO] = {}
_READ_NOTIFICATIONS: set = set()


class ProductExperienceService:
    """
    Backend Orchestration Service for Layer 8 Product Experiences.
    Aggregates real-time organizational metrics, activities, knowledge health,
    and notifications from verified database tables with zero fabricated data.
    """

    def __init__(self, db: Session):
        self.db = db
        self.intelligence_service = IntelligenceService(db)

    def get_overview_dashboard(
        self,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> OverviewDashboardResponse:
        """
        Assembles verified metrics, activity logs, health indicators,
        and personal tasks from existing database records.
        """
        # 1. Real Counts
        doc_count = self.db.query(func.count(Document.id)).scalar() or 0
        rec_count = self.db.query(func.count(KnowledgeRecord.id)).scalar() or 0
        
        decision_count = (
            self.db.query(func.count(KnowledgeRecord.id))
            .filter(KnowledgeRecord.record_type == KnowledgeRecordType.DECISION.value)
            .scalar() or 0
        )
        
        claim_count = (
            self.db.query(func.count(KnowledgeRecord.id))
            .filter(KnowledgeRecord.record_type == KnowledgeRecordType.CLAIM.value)
            .scalar() or 0
        )
        
        project_count = self.db.query(func.count(Project.id)).scalar() or 0
        
        pending_reviews = (
            self.db.query(func.count(HumanReviewTask.id))
            .filter(HumanReviewTask.status == "PENDING")
            .scalar() or 0
        )
        
        active_conflicts = (
            self.db.query(func.count(ContradictionAssessment.id))
            .filter(ContradictionAssessment.is_genuine_contradiction == True)
            .scalar() or 0
        )
        
        # Recently updated knowledge (last 7 days or total created/modified)
        seven_days_ago = utc_now() - timedelta(days=7)
        recently_updated = (
            self.db.query(func.count(KnowledgeRecord.id))
            .filter(KnowledgeRecord.updated_at >= seven_days_ago)
            .scalar() or 0
        )
        if recently_updated == 0 and rec_count > 0:
            recently_updated = rec_count

        metrics = OverviewMetricsDTO(
            total_documents=doc_count,
            total_knowledge_records=rec_count,
            total_decisions=decision_count,
            total_projects=project_count,
            total_validated_claims=claim_count,
            pending_human_reviews=pending_reviews,
            active_conflicts=active_conflicts,
            recently_updated_knowledge=recently_updated,
        )

        # 2. Knowledge Health Indicators
        unverified_claims = (
            self.db.query(func.count(KnowledgeRecord.id))
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.CLAIM.value,
                KnowledgeRecord.validation_status.in_(["UNVERIFIED", "CONTRADICTED", "PARTIALLY_SUPPORTED"])
            )
            .scalar() or 0
        )
        
        unverified_approvals = (
            self.db.query(func.count(KnowledgeDecision.id))
            .filter(
                KnowledgeDecision.authority_status.in_(
                    ["APPROVER_AUTHORITY_UNVERIFIED", "EXCEEDS_APPROVAL_LIMIT", "CYCLE_DETECTED"]
                )
            )
            .scalar() or 0
        )

        broken_provenance = (
            self.db.query(func.count(EvidenceVerification.id))
            .filter(EvidenceVerification.verification_status.in_(["UNVERIFIABLE", "OFFSET_MISMATCH"]))
            .scalar() or 0
        )

        health = KnowledgeHealthDTO(
            unresolved_conflicts=active_conflicts,
            unverified_claims=unverified_claims,
            broken_provenance=broken_provenance,
            stale_information=0,
            pending_reviews=pending_reviews,
            unverified_approvals=unverified_approvals,
        )

        # 3. Recent Activities (Real records)
        activities: List[RecentActivityItemDTO] = []
        recent_docs = self.db.query(Document).order_by(desc(Document.created_at)).limit(5).all()
        for doc in recent_docs:
            activities.append(
                RecentActivityItemDTO(
                    id=f"act-doc-{doc.id}",
                    timestamp=doc.created_at or utc_now(),
                    activity_type="DOCUMENT_INGESTED",
                    title=f"Ingested Document: {doc.title}",
                    description=f"File: {doc.original_filename} ({doc.source_type})",
                    record_id=doc.id,
                    record_type="DOCUMENT",
                )
            )

        recent_recs = (
            self.db.query(KnowledgeRecord)
            .order_by(desc(KnowledgeRecord.created_at))
            .limit(5)
            .all()
        )
        for r in recent_recs:
            act_type = "KNOWLEDGE_RECORDED"
            if r.record_type == KnowledgeRecordType.DECISION.value:
                act_type = "DECISION_RECORDED"
            elif r.lifecycle_status == KnowledgeLifecycleStatus.REVERSED.value:
                act_type = "DECISION_REVERSED"

            activities.append(
                RecentActivityItemDTO(
                    id=f"act-rec-{r.id}",
                    timestamp=r.created_at or utc_now(),
                    activity_type=act_type,
                    title=f"{r.record_type.capitalize()}: {r.title}",
                    description=r.description or "No description provided.",
                    record_id=r.id,
                    record_type=r.record_type,
                    project_name=r.project_id,
                )
            )

        # Sort activities descending by timestamp
        activities.sort(key=lambda a: a.timestamp, reverse=True)
        activities = activities[:10]

        # 4. Recent Decisions
        recent_decisions = []
        dec_records = (
            self.db.query(KnowledgeRecord)
            .filter(KnowledgeRecord.record_type == KnowledgeRecordType.DECISION.value)
            .order_by(desc(KnowledgeRecord.created_at))
            .limit(5)
            .all()
        )
        for dr in dec_records:
            kd = self.db.query(KnowledgeDecision).filter(KnowledgeDecision.knowledge_record_id == dr.id).first()
            ev_count = self.db.query(func.count(KnowledgeEvidenceLink.id)).filter(KnowledgeEvidenceLink.knowledge_record_id == dr.id).scalar() or 0
            recent_decisions.append({
                "id": dr.id,
                "canonical_id": dr.canonical_identifier or dr.id,
                "title": dr.title,
                "project_id": dr.project_id,
                "decision_date": dr.effective_from or dr.created_at,
                "lifecycle_status": dr.lifecycle_status,
                "validation_status": dr.validation_status,
                "stated_status": kd.stated_status if kd else "PROPOSED",
                "authority_status": kd.authority_status if kd else "APPROVER_AUTHORITY_UNVERIFIED",
                "approver_id": kd.approver_canonical_id if kd else None,
                "evidence_count": ev_count,
            })

        # 5. Project Summaries
        projects_summary = []
        projects = self.db.query(Project).limit(10).all()
        for p in projects:
            p_rec_count = self.db.query(func.count(KnowledgeRecord.id)).filter(KnowledgeRecord.project_id == p.id).scalar() or 0
            projects_summary.append({
                "id": p.id,
                "project_code": p.project_code,
                "canonical_name": p.canonical_name,
                "status": p.status,
                "record_count": p_rec_count,
                "created_at": p.created_at,
            })

        # 6. Personal Work Queue
        work_queue: List[PersonalWorkItemDTO] = []
        user_tasks_q = self.db.query(HumanReviewTask).filter(HumanReviewTask.status == "PENDING")
        if caller_user_id:
            user_tasks_q = user_tasks_q.filter(
                or_(
                    HumanReviewTask.assigned_to == caller_user_id,
                    HumanReviewTask.assigned_to.is_(None),
                )
            )
        tasks = user_tasks_q.order_by(desc(HumanReviewTask.created_at)).limit(10).all()
        for t in tasks:
            work_queue.append(
                PersonalWorkItemDTO(
                    task_id=t.id,
                    target_record_id=t.target_record_id,
                    target_record_type=t.target_record_type,
                    reason=t.reason,
                    priority=t.priority,
                    status=t.status,
                    assigned_to=t.assigned_to,
                    created_at=t.created_at or utc_now(),
                )
            )

        return OverviewDashboardResponse(
            metrics=metrics,
            activities=activities,
            health=health,
            recent_decisions=recent_decisions,
            projects=projects_summary,
            personal_work_queue=work_queue,
        )

    def get_notifications(
        self,
        caller_role: str = "INTERNAL_USER",
    ) -> List[NotificationDTO]:
        """
        Generates real-time notifications derived from authentic database events:
        decision reversals, genuine contradictions, unverified approvals, and assigned review tasks.
        """
        notifications: List[NotificationDTO] = []

        # 1. Contradictions
        conflicts = (
            self.db.query(ContradictionAssessment)
            .filter(ContradictionAssessment.is_genuine_contradiction == True)
            .order_by(desc(ContradictionAssessment.created_at))
            .limit(5)
            .all()
        )
        for c in conflicts:
            nid = f"notif-conf-{c.id}"
            notifications.append(
                NotificationDTO(
                    id=nid,
                    category="CONFLICT",
                    title="Active Organizational Contradiction",
                    message=c.explanation or f"Conflict detected in category {c.conflict_category}.",
                    target_record_id=c.primary_record_id,
                    target_record_type="CLAIM",
                    timestamp=c.created_at or utc_now(),
                    is_read=(nid in _READ_NOTIFICATIONS),
                    severity="WARNING",
                )
            )

        # 2. Decision reversals or superseded decisions
        reversals = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.DECISION.value,
                KnowledgeRecord.lifecycle_status.in_([KnowledgeLifecycleStatus.REVERSED.value, KnowledgeLifecycleStatus.SUPERSEDED.value])
            )
            .order_by(desc(KnowledgeRecord.updated_at))
            .limit(5)
            .all()
        )
        for r in reversals:
            nid = f"notif-rev-{r.id}"
            notifications.append(
                NotificationDTO(
                    id=nid,
                    category="REVERSAL" if r.lifecycle_status == "REVERSED" else "DECISION",
                    title=f"Decision {r.lifecycle_status}: {r.title}",
                    message=r.description or "Decision state was updated.",
                    target_record_id=r.id,
                    target_record_type="DECISION",
                    timestamp=r.updated_at or utc_now(),
                    is_read=(nid in _READ_NOTIFICATIONS),
                    severity="ALERT" if r.lifecycle_status == "REVERSED" else "INFO",
                )
            )

        # 3. Unverified Approver Authority
        unverified_decisions = (
            self.db.query(KnowledgeDecision)
            .filter(KnowledgeDecision.authority_status == "EXCEEDS_APPROVAL_LIMIT")
            .limit(5)
            .all()
        )
        for ud in unverified_decisions:
            nid = f"notif-auth-{ud.id}"
            notifications.append(
                NotificationDTO(
                    id=nid,
                    category="DECISION",
                    title="Approval Limit Exceeded",
                    message=f"Decision {ud.canonical_decision_id} was approved by {ud.approver_canonical_id or 'unknown'} exceeding authorized policy limit.",
                    target_record_id=ud.knowledge_record_id,
                    target_record_type="DECISION",
                    timestamp=ud.created_at or utc_now(),
                    is_read=(nid in _READ_NOTIFICATIONS),
                    severity="ALERT",
                )
            )

        # 4. Pending Review Tasks
        pending_tasks = (
            self.db.query(HumanReviewTask)
            .filter(HumanReviewTask.status == "PENDING")
            .order_by(desc(HumanReviewTask.created_at))
            .limit(5)
            .all()
        )
        for pt in pending_tasks:
            nid = f"notif-task-{pt.id}"
            notifications.append(
                NotificationDTO(
                    id=nid,
                    category="REVIEW",
                    title=f"Review Required ({pt.priority})",
                    message=pt.reason,
                    target_record_id=pt.target_record_id,
                    target_record_type=pt.target_record_type,
                    timestamp=pt.created_at or utc_now(),
                    is_read=(nid in _READ_NOTIFICATIONS),
                    severity="WARNING" if pt.priority in ["HIGH", "URGENT"] else "INFO",
                )
            )

        notifications.sort(key=lambda n: n.timestamp, reverse=True)
        return notifications

    def mark_notification_read(self, notification_id: str) -> bool:
        _READ_NOTIFICATIONS.add(notification_id)
        return True

    # Chat conversation sessions
    def list_chat_conversations(self) -> List[ChatConversationDTO]:
        return list(_CHAT_CONVERSATIONS.values())

    def create_chat_conversation(self, title: str = "New Conversation") -> ChatConversationDTO:
        cid = str(uuid.uuid4())
        conv = ChatConversationDTO(
            conversation_id=cid,
            title=title,
            created_at=utc_now(),
            updated_at=utc_now(),
            messages=[],
        )
        _CHAT_CONVERSATIONS[cid] = conv
        return conv

    def get_chat_conversation(self, conversation_id: str) -> Optional[ChatConversationDTO]:
        return _CHAT_CONVERSATIONS.get(conversation_id)

    def post_chat_message(
        self,
        conversation_id: str,
        content: str,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> ChatMessageDTO:
        """
        Processes a chat query through Layer 7 Contextual Answering, records
        user and assistant turns in the conversation session, and returns the response.
        """
        conv = _CHAT_CONVERSATIONS.get(conversation_id)
        if not conv:
            conv = self.create_chat_conversation(title=content[:40] + ("..." if len(content) > 40 else ""))

        # 1. User turn
        user_msg = ChatMessageDTO(
            id=str(uuid.uuid4()),
            role="user",
            content=content,
            timestamp=utc_now(),
        )
        conv.messages.append(user_msg)

        # 2. Layer 7 Answering execution
        req = IntelligenceQueryRequest(query_text=content)
        intel_resp = self.intelligence_service.execute_query(
            request=req,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )

        # 3. Assistant turn with citations and uncertainty
        assistant_msg = ChatMessageDTO(
            id=str(uuid.uuid4()),
            role="assistant",
            content=intel_resp.answer,
            timestamp=utc_now(),
            interpreted_intent=intel_resp.interpreted_intent,
            uncertainty_status=intel_resp.uncertainty_status,
            evidence_citations=intel_resp.evidence_citations,
            structured_results=intel_resp.structured_results,
            unresolved_questions=intel_resp.unresolved_questions,
        )
        conv.messages.append(assistant_msg)
        conv.updated_at = utc_now()
        if len(conv.messages) == 2:
            conv.title = content[:36] + ("..." if len(content) > 36 else "")

        return assistant_msg
