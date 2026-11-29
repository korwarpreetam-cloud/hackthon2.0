from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class UserDTO(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    organization_id: str
    department: Optional[str] = None
    employee_id: Optional[str] = None
    role: str
    is_active: bool
    custom_permissions: List[str] = Field(default_factory=list)
    denied_permissions: List[str] = Field(default_factory=list)
    effective_permissions: List[str] = Field(default_factory=list)
    created_at: datetime

    model_config = {"from_attributes": True}


class CreateUserRequest(BaseModel):
    username: str
    email: str
    password: str
    full_name: str
    organization_id: str = "org-acme"
    department: Optional[str] = None
    employee_id: Optional[str] = None
    role: str = "EMPLOYEE"
    custom_permissions: List[str] = Field(default_factory=list)
    denied_permissions: List[str] = Field(default_factory=list)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int = 86400
    user: UserDTO


class SecurityAuditLogDTO(BaseModel):
    id: str
    actor_user_id: str
    actor_username: str
    actor_role: str
    organization_id: str
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    resource_classification: str
    decision: str
    reason: Optional[str] = None
    ip_address: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class UserAccessOverviewDTO(BaseModel):
    user_id: str
    username: str
    organization_id: str
    department: Optional[str] = None
    role: str
    clearance_level: str
    effective_permissions: List[str]
    accessible_projects: List[str]
    is_admin: bool


class UpdateUserRoleRequest(BaseModel):
    role: str
    reason: str


class UpdateUserPermissionsRequest(BaseModel):
    custom_permissions: List[str]
    denied_permissions: List[str]
    reason: str


class EvaluateAccessRequest(BaseModel):
    resource_type: str = "DOCUMENT"  # DOCUMENT, DECISION, KNOWLEDGE_RECORD
    resource_id: str
    break_glass_reason: Optional[str] = None


class EvaluateAccessResponse(BaseModel):
    decision: str  # GRANTED, DENIED
    explanation: str
    user_id: str
    user_role: str
    clearance_level: str
    user_projects: List[str]
    is_quarantined: bool = False
