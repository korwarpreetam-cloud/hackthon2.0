from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ResolutionStatus(str, Enum):
    RESOLVED = "RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"
    NOT_AN_EMPLOYEE = "NOT_AN_EMPLOYEE"
    CANDIDATE = "CANDIDATE"


class ResolutionMethod(str, Enum):
    EXACT_ID = "EXACT_ID"
    EXACT_EMAIL = "EXACT_EMAIL"
    CANONICAL_NAME = "CANONICAL_NAME"
    ALIAS = "ALIAS"
    NORMALIZED_NAME = "NORMALIZED_NAME"
    METADATA_MATCH = "METADATA_MATCH"
    CONTEXT_ASSISTED = "CONTEXT_ASSISTED"
    UNRESOLVED = "UNRESOLVED"


class OwnershipRole(str, Enum):
    AUTHOR = "AUTHOR"
    UPLOADER = "UPLOADER"
    OWNER = "OWNER"
    LAST_EDITOR = "LAST_EDITOR"
    PROJECT_OWNER = "PROJECT_OWNER"
    RESPONSIBLE_TEAM = "RESPONSIBLE_TEAM"
    REVIEWER = "REVIEWER"
    APPROVER = "APPROVER"


class ClassificationLabel(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class RelationshipType(str, Enum):
    AUTHORED_BY = "AUTHORED_BY"
    UPLOADED_BY = "UPLOADED_BY"
    OWNED_BY = "OWNED_BY"
    BELONGS_TO_PROJECT = "BELONGS_TO_PROJECT"
    SUBSEQUENT_VERSION_OF = "SUBSEQUENT_VERSION_OF"
    RESPONSIBLE_FOR = "RESPONSIBLE_FOR"
    MENTIONS_EMPLOYEE = "MENTIONS_EMPLOYEE"
    MENTIONS_PROJECT = "MENTIONS_PROJECT"
    REVIEWED_BY = "REVIEWED_BY"


class RelationshipStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    CANDIDATE = "CANDIDATE"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"


class ContextProcessingStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"


# --- Employee Models ---
class EmployeeBase(BaseModel):
    employee_id: str
    canonical_name: str
    email: str
    department: Optional[str] = None
    role_title: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class EmployeeCreate(EmployeeBase):
    aliases: List[str] = Field(default_factory=list)


class EmployeeRead(EmployeeBase):
    id: str
    is_active: bool
    created_at: datetime
    aliases: List[str] = Field(default_factory=list)


class EmployeeResolveRequest(BaseModel):
    query_text: str
    document_context: Optional[str] = None
    department_hint: Optional[str] = None


class EmployeeMentionOutput(BaseModel):
    mention_id: str
    original_text: str
    employee_id: Optional[str] = None
    canonical_name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    chunk_id: Optional[str] = None
    resolution_status: ResolutionStatus
    resolution_method: ResolutionMethod
    confidence: float
    evidence: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


# --- Project Models ---
class ProjectBase(BaseModel):
    project_code: str
    canonical_name: str
    description: Optional[str] = None
    department: Optional[str] = None
    status: str = "ACTIVE"
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class ProjectCreate(ProjectBase):
    aliases: List[str] = Field(default_factory=list)
    lead_employee_id: Optional[str] = None
    owner_employee_id: Optional[str] = None


class ProjectRead(ProjectBase):
    id: str
    is_active: bool
    created_at: datetime
    aliases: List[str] = Field(default_factory=list)
    lead_name: Optional[str] = None
    resource_count: Optional[int] = 0
    decision_count: Optional[int] = 0
    name: Optional[str] = None


class ProjectResolveRequest(BaseModel):
    query_text: str
    document_context: Optional[str] = None
    department_hint: Optional[str] = None


class ProjectMentionOutput(BaseModel):
    project_mention_id: str
    original_text: str
    project_id: Optional[str] = None
    project_code: Optional[str] = None
    canonical_name: Optional[str] = None
    department: Optional[str] = None
    chunk_id: Optional[str] = None
    resolution_status: ResolutionStatus
    resolution_method: ResolutionMethod
    confidence: float
    evidence: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


# --- Ownership Models ---
class OwnershipOutput(BaseModel):
    ownership_id: str
    resource_id: str
    resource_type: str = "DOCUMENT"
    person_id: Optional[str] = None
    person_name: Optional[str] = None
    team_name: Optional[str] = None
    ownership_role: OwnershipRole
    source_document_id: str
    source_chunk_id: Optional[str] = None
    resolution_status: ResolutionStatus
    evidence: Dict[str, Any] = Field(default_factory=dict)
    confidence: float
    recorded_at: Optional[datetime] = None


# --- Temporal Models ---
class TimeExpressionDetail(BaseModel):
    original_expression: str
    resolved_datetime: Optional[datetime] = None
    context_type: str = "EVENT"  # EVENT, EFFECTIVE_DATE, EXPIRATION, MENTIONED
    chunk_id: Optional[str] = None
    confidence: float = 1.0


class TemporalContextOutput(BaseModel):
    document_created_at: Optional[datetime] = None
    document_modified_at: Optional[datetime] = None
    uploaded_at: Optional[datetime] = None
    recorded_at: Optional[datetime] = None
    event_time: Optional[datetime] = None
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    timezone: Optional[str] = None
    time_expressions: List[TimeExpressionDetail] = Field(default_factory=list)
    resolution_status: ResolutionStatus = ResolutionStatus.RESOLVED


# --- Version Context Models ---
class VersionContextOutput(BaseModel):
    document_id: str
    source_id: str
    version_number: int
    parent_document_id: Optional[str] = None
    content_hash: str
    previous_version_id: Optional[str] = None
    total_known_versions: int = 1
    version_created_at: datetime
    version_recorded_at: Optional[datetime] = None
    is_latest: bool = True


# --- Permission Context Models ---
class DocumentAccessPolicyCreate(BaseModel):
    classification: ClassificationLabel = ClassificationLabel.INTERNAL
    allowed_roles: List[str] = Field(default_factory=list)
    allowed_departments: List[str] = Field(default_factory=list)
    allowed_users: List[str] = Field(default_factory=list)
    allowed_projects: List[str] = Field(default_factory=list)
    is_quarantined: bool = False


class AccessContextOutput(BaseModel):
    document_id: str
    classification: ClassificationLabel
    allowed_roles: List[str] = Field(default_factory=list)
    allowed_departments: List[str] = Field(default_factory=list)
    allowed_users: List[str] = Field(default_factory=list)
    allowed_projects: List[str] = Field(default_factory=list)
    policy_source: str
    is_quarantined: bool = False
    is_accessible_to_caller: bool = True
    quarantine_reason: Optional[str] = None


# --- Relationship Models ---
class RelationshipOutput(BaseModel):
    relationship_id: str
    source_record_id: str
    source_record_type: str
    target_record_id: str
    target_record_type: str
    relationship_type: RelationshipType
    source_document_id: str
    source_chunk_id: Optional[str] = None
    evidence: Dict[str, Any] = Field(default_factory=dict)
    confidence: float
    resolution_method: str
    resolution_status: RelationshipStatus
    created_at: Optional[datetime] = None


# --- Resolution Summary ---
class ResolutionSummary(BaseModel):
    total_employees_mentioned: int = 0
    resolved_employees_count: int = 0
    ambiguous_employees_count: int = 0
    total_projects_mentioned: int = 0
    resolved_projects_count: int = 0
    ambiguous_projects_count: int = 0
    ownership_assignments_count: int = 0
    temporal_expressions_count: int = 0
    relationships_count: int = 0
    is_quarantined: bool = False


# ======================================================================
# MASTER OUTPUT CONTRACT FOR LAYER 3: AI EXTRACTION LAYER
# ======================================================================
class Layer3DocumentOutput(BaseModel):
    """
    Standardized Context-Enriched Document Object produced by Layer 2
    for consumption by Layer 3.
    """
    document_id: str
    source_id: str
    source_type: str
    title: str
    document_metadata: Dict[str, Any] = Field(default_factory=dict)
    raw_text: Optional[str] = None
    cleaned_text: Optional[str] = None
    employee_mentions: List[EmployeeMentionOutput] = Field(default_factory=list)
    project_associations: List[ProjectMentionOutput] = Field(default_factory=list)
    ownership: List[OwnershipOutput] = Field(default_factory=list)
    temporal_context: TemporalContextOutput
    version_context: VersionContextOutput
    access_context: AccessContextOutput
    related_records: List[RelationshipOutput] = Field(default_factory=list)
    resolution_summary: ResolutionSummary
    processing_status: ContextProcessingStatus
