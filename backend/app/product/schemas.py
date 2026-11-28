from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from backend.app.intelligence.enums import UncertaintyStatus, QueryIntent
from backend.app.intelligence.schemas import CitationDTO


class OverviewMetricsDTO(BaseModel):
    total_documents: int = 0
    total_knowledge_records: int = 0
    total_decisions: int = 0
    total_projects: int = 0
    total_validated_claims: int = 0
    pending_human_reviews: int = 0
    active_conflicts: int = 0
    recently_updated_knowledge: int = 0


class RecentActivityItemDTO(BaseModel):
    id: str
    timestamp: datetime
    activity_type: str  # e.g., "DOCUMENT_INGESTED", "DECISION_RECORDED", "DECISION_REVERSED", "REVIEW_RESOLVED"
    title: str
    description: str
    record_id: Optional[str] = None
    record_type: Optional[str] = None
    project_name: Optional[str] = None


class KnowledgeHealthDTO(BaseModel):
    unresolved_conflicts: int = 0
    unverified_claims: int = 0
    broken_provenance: int = 0
    stale_information: int = 0
    pending_reviews: int = 0
    unverified_approvals: int = 0


class PersonalWorkItemDTO(BaseModel):
    task_id: str
    target_record_id: str
    target_record_type: str
    reason: str
    priority: str
    status: str
    assigned_to: Optional[str] = None
    created_at: datetime


class OverviewDashboardResponse(BaseModel):
    metrics: OverviewMetricsDTO
    activities: List[RecentActivityItemDTO] = []
    health: KnowledgeHealthDTO
    recent_decisions: List[Dict[str, Any]] = []
    projects: List[Dict[str, Any]] = []
    personal_work_queue: List[PersonalWorkItemDTO] = []
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class NotificationDTO(BaseModel):
    id: str
    category: str  # "DECISION", "REVERSAL", "CONFLICT", "REVIEW", "PROJECT", "EVIDENCE"
    title: str
    message: str
    target_record_id: Optional[str] = None
    target_record_type: Optional[str] = None
    timestamp: datetime
    is_read: bool = False
    severity: str = "INFO"  # "INFO", "WARNING", "ALERT"


class ChatMessageDTO(BaseModel):
    id: str
    role: str  # "user" | "assistant"
    content: str
    timestamp: datetime
    interpreted_intent: Optional[QueryIntent] = None
    uncertainty_status: Optional[UncertaintyStatus] = None
    evidence_citations: List[CitationDTO] = []
    structured_results: Dict[str, Any] = {}
    unresolved_questions: List[str] = []


class ChatConversationDTO(BaseModel):
    conversation_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageDTO] = []
