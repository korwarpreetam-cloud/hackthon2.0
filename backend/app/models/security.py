import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    JSON,
    Index,
)
from sqlalchemy.orm import relationship
from backend.app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserAccount(Base):
    """
    Centralized user account and trusted identity record.
    Stores trusted server-side roles, organization tenant ID, department,
    and granular permission grants / explicit denials.
    """
    __tablename__ = "user_accounts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    username = Column(String(128), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    organization_id = Column(String(64), nullable=False, default="org-acme", index=True)
    department = Column(String(128), nullable=True, index=True)
    employee_id = Column(
        String(36),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    role = Column(String(64), default="EMPLOYEE", nullable=False, index=True)
    # ADMIN, EXECUTIVE, MANAGER, LEAD, EMPLOYEE, AUDITOR, RESTRICTED
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    custom_permissions = Column(JSON, default=list, nullable=False)
    denied_permissions = Column(JSON, default=list, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    employee = relationship("Employee")
    chat_conversations = relationship("ChatConversation", back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_user_org_role", "organization_id", "role"),
        Index("ix_user_active_email", "is_active", "email"),
    )


class SecurityAuditLog(Base):
    """
    Immutable security audit trail recording authentication, authorization decisions,
    permission checks, administrative actions, and data access.
    """
    __tablename__ = "security_audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    actor_user_id = Column(String(64), nullable=False, index=True)
    actor_username = Column(String(128), nullable=False)
    actor_role = Column(String(64), nullable=False, index=True)
    organization_id = Column(String(64), nullable=False, index=True)
    action = Column(String(64), nullable=False, index=True)
    # DOCUMENT_ACCESS, DOCUMENT_DENIED, DECISION_VIEW, GRAPH_TRAVERSAL, AI_QUERY, ROLE_CHANGED, EXPORT_REQUESTED, SEARCH_ATTEMPTED
    resource_type = Column(String(64), nullable=False, index=True)
    # DOCUMENT, DECISION, PROJECT, CHAT, GRAPH, SYSTEM, CLAIM
    resource_id = Column(String(64), nullable=True, index=True)
    resource_classification = Column(String(32), default="INTERNAL", nullable=False)
    decision = Column(String(16), nullable=False, index=True)  # GRANTED, DENIED
    reason = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    metadata_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_audit_org_action", "organization_id", "action"),
        Index("ix_audit_actor_created", "actor_user_id", "created_at"),
    )


class ChatConversation(Base):
    """
    Database-backed chat session replacing insecure in-memory storage.
    Enforces user ownership and organization tenant boundaries.
    """
    __tablename__ = "chat_conversations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(
        String(36),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id = Column(String(64), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("UserAccount", back_populates="chat_conversations")
    messages = relationship(
        "ChatHistoryMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatHistoryMessage.created_at.asc()",
    )


class ChatHistoryMessage(Base):
    """
    Persistent message history inside an authorized chat conversation.
    """
    __tablename__ = "chat_history_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column(
        String(36),
        ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_type = Column(String(16), nullable=False)  # USER, ASSISTANT, SYSTEM
    sender_user_id = Column(String(64), nullable=True)
    content = Column(Text, nullable=False)
    citations_json = Column(JSON, default=list, nullable=False)
    uncertainty_status = Column(String(64), default="CONFIDENTLY_SUPPORTED", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    conversation = relationship("ChatConversation", back_populates="messages")
