import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    JSON,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from backend.app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Employee(Base):
    __tablename__ = "employees"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    employee_id = Column(String(64), unique=True, nullable=False, index=True)  # e.g. "EMP001"
    canonical_name = Column(String(255), nullable=False, index=True)  # e.g. "Alex Morgan"
    email = Column(String(255), unique=True, nullable=False, index=True)
    department = Column(String(128), nullable=True, index=True)
    role_title = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    aliases = relationship("EmployeeAlias", back_populates="employee", cascade="all, delete-orphan")
    project_memberships = relationship("ProjectMembership", back_populates="employee", cascade="all, delete-orphan")


class EmployeeAlias(Base):
    __tablename__ = "employee_aliases"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    employee_id = Column(
        String(36),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alias = Column(String(255), nullable=False, index=True)
    alias_type = Column(String(64), default="nickname", nullable=False)  # nickname, short_name, slack_handle
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    employee = relationship("Employee", back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("employee_id", "alias", name="uq_employee_alias"),
    )


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_code = Column(String(64), unique=True, nullable=False, index=True)  # e.g. "PRJ-ATLAS"
    canonical_name = Column(String(255), unique=True, nullable=False, index=True)  # e.g. "Project Atlas"
    description = Column(Text, nullable=True)
    department = Column(String(128), nullable=True, index=True)
    status = Column(String(64), default="ACTIVE", nullable=False)  # ACTIVE, ARCHIVED, PLANNING
    is_active = Column(Boolean, default=True, nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    aliases = relationship("ProjectAlias", back_populates="project", cascade="all, delete-orphan")
    memberships = relationship("ProjectMembership", back_populates="project", cascade="all, delete-orphan")


class ProjectAlias(Base):
    __tablename__ = "project_aliases"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alias = Column(String(255), nullable=False, index=True)
    alias_type = Column(String(64), default="short_name", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    project = relationship("Project", back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("project_id", "alias", name="uq_project_alias"),
    )


class ProjectMembership(Base):
    __tablename__ = "project_memberships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    employee_id = Column(
        String(36),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(64), default="MEMBER", nullable=False)  # LEAD, OWNER, MEMBER, CONTRIBUTOR
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    project = relationship("Project", back_populates="memberships")
    employee = relationship("Employee", back_populates="project_memberships")

    __table_args__ = (
        UniqueConstraint("project_id", "employee_id", name="uq_project_membership"),
    )


class EmployeeMention(Base):
    __tablename__ = "employee_mentions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    original_text = Column(String(255), nullable=False)
    employee_id = Column(
        String(36),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resolution_status = Column(String(32), nullable=False, index=True)  # RESOLVED, AMBIGUOUS, UNRESOLVED, NOT_AN_EMPLOYEE
    resolution_method = Column(String(64), nullable=False)  # EXACT_ID, EXACT_EMAIL, CANONICAL_NAME, ALIAS, CONTEXT_ASSISTED, UNRESOLVED
    confidence = Column(Float, nullable=False)
    evidence = Column(JSON, nullable=False, default=dict)
    start_pos = Column(Integer, nullable=True)
    end_pos = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    employee = relationship("Employee")


class ProjectMention(Base):
    __tablename__ = "project_mentions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    original_text = Column(String(255), nullable=False)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resolution_status = Column(String(32), nullable=False, index=True)  # RESOLVED, AMBIGUOUS, UNRESOLVED
    resolution_method = Column(String(64), nullable=False)  # EXACT_ID, CANONICAL_NAME, ALIAS, METADATA_MATCH, CONTEXT_ASSISTED
    confidence = Column(Float, nullable=False)
    evidence = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    project = relationship("Project")


class DocumentOwnership(Base):
    __tablename__ = "document_ownerships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id = Column(
        String(36),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    ownership_role = Column(String(64), nullable=False, index=True)
    # AUTHOR, UPLOADER, OWNER, LAST_EDITOR, PROJECT_OWNER, RESPONSIBLE_TEAM, REVIEWER, APPROVER
    person_id = Column(
        String(36),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    team_name = Column(String(128), nullable=True)
    resolution_status = Column(String(32), nullable=False, default="RESOLVED")  # RESOLVED, CANDIDATE, UNRESOLVED
    evidence = Column(JSON, nullable=False, default=dict)
    confidence = Column(Float, nullable=False, default=1.0)
    recorded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    person = relationship("Employee")


class DocumentTemporalContext(Base):
    __tablename__ = "document_temporal_contexts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    document_created_at = Column(DateTime(timezone=True), nullable=True)
    document_modified_at = Column(DateTime(timezone=True), nullable=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=True)
    recorded_at = Column(DateTime(timezone=True), nullable=True)
    event_time = Column(DateTime(timezone=True), nullable=True)
    effective_from = Column(DateTime(timezone=True), nullable=True)
    effective_to = Column(DateTime(timezone=True), nullable=True)
    timezone = Column(String(64), nullable=True)
    original_time_expressions = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class DocumentAccessPolicy(Base):
    __tablename__ = "document_access_policies"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    classification = Column(String(32), default="INTERNAL", nullable=False, index=True)
    # PUBLIC, INTERNAL, CONFIDENTIAL, RESTRICTED
    allowed_roles = Column(JSON, nullable=False, default=list)
    allowed_departments = Column(JSON, nullable=False, default=list)
    allowed_users = Column(JSON, nullable=False, default=list)  # employee IDs
    allowed_projects = Column(JSON, nullable=False, default=list)  # project IDs
    policy_source = Column(String(128), default="DEFAULT_INTERNAL", nullable=False)
    is_quarantined = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class RecordRelationship(Base):
    __tablename__ = "record_relationships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    source_record_id = Column(String(36), nullable=False, index=True)
    source_record_type = Column(String(64), nullable=False, index=True)  # DOCUMENT, EMPLOYEE, PROJECT, TEAM
    target_record_id = Column(String(36), nullable=False, index=True)
    target_record_type = Column(String(64), nullable=False, index=True)  # DOCUMENT, EMPLOYEE, PROJECT, TEAM
    relationship_type = Column(String(64), nullable=False, index=True)
    # AUTHORED_BY, BELONGS_TO_PROJECT, SUBSEQUENT_VERSION_OF, RESPONSIBLE_FOR, MENTIONS_EMPLOYEE, MENTIONS_PROJECT
    source_document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_chunk_id = Column(String(36), nullable=True)
    evidence = Column(JSON, nullable=False, default=dict)
    confidence = Column(Float, nullable=False, default=1.0)
    resolution_method = Column(String(64), nullable=False)
    resolution_status = Column(String(32), default="CONFIRMED", nullable=False, index=True)  # CONFIRMED, CANDIDATE, AMBIGUOUS, UNRESOLVED
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        Index("ix_relationships_src_tgt", "source_record_id", "target_record_id", "relationship_type"),
    )


class DocumentContextRecord(Base):
    __tablename__ = "document_contexts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    processing_status = Column(String(32), default="COMPLETED", nullable=False, index=True)  # PENDING, PROCESSING, COMPLETED, FAILED, PARTIAL
    resolution_summary = Column(JSON, nullable=False, default=dict)
    enriched_payload = Column(JSON, nullable=False, default=dict)  # Complete Layer 3 cached payload
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
