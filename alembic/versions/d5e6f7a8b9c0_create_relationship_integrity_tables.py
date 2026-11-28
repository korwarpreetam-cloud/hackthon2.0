"""create relationship integrity and evidence tables

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-11-29 03:51:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector

# revision identifiers, used by Alembic.
revision: str = 'd5e6f7a8b9c0'
down_revision: Union[str, None] = 'c4d5e6f7a8b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)
    existing_tables = inspector.get_table_names()

    # 1. Update knowledge_relationships with new Feature 5 columns if missing
    if "knowledge_relationships" in existing_tables:
        existing_cols = [c["name"] for c in inspector.get_columns("knowledge_relationships")]
        
        new_cols = [
            ("organization_id", sa.Column("organization_id", sa.String(36), default="org-acme-corp", nullable=True)),
            ("source_document_id", sa.Column("source_document_id", sa.String(36), nullable=True)),
            ("source_document_version", sa.Column("source_document_version", sa.Integer(), default=1, nullable=True)),
            ("exact_quote", sa.Column("exact_quote", sa.Text(), nullable=True)),
            ("source_location", sa.Column("source_location", sa.String(255), nullable=True)),
            ("evidence_classification", sa.Column("evidence_classification", sa.String(32), default="INTERNAL", nullable=True)),
            ("evidence_validation_status", sa.Column("evidence_validation_status", sa.String(32), default="SUPPORTED", nullable=True)),
            ("valid_from", sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True)),
            ("valid_to", sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True)),
            ("recorded_at", sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True)),
            ("superseded_at", sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True)),
            ("verification_status", sa.Column("verification_status", sa.String(32), default="CANDIDATE", nullable=True)),
            ("confidence_score", sa.Column("confidence_score", sa.Float(), default=0.8, nullable=True)),
            ("validation_reason", sa.Column("validation_reason", sa.Text(), nullable=True)),
            ("reviewed_by_user_id", sa.Column("reviewed_by_user_id", sa.String(36), nullable=True)),
            ("reviewed_at", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True)),
            ("dispute_reason", sa.Column("dispute_reason", sa.Text(), nullable=True)),
            ("classification", sa.Column("classification", sa.String(32), default="INTERNAL", nullable=True)),
            ("is_restricted", sa.Column("is_restricted", sa.Boolean(), default=False, nullable=True)),
            ("creation_source", sa.Column("creation_source", sa.String(64), default="AI_EXTRACTION", nullable=True)),
            ("update_reason", sa.Column("update_reason", sa.String(255), nullable=True)),
            ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
        ]
        
        for col_name, col_def in new_cols:
            if col_name not in existing_cols:
                op.add_column("knowledge_relationships", col_def)

    # 2. Create relationship_evidence_links if not exists
    if "relationship_evidence_links" not in existing_tables:
        op.create_table(
            "relationship_evidence_links",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("relationship_id", sa.String(36), sa.ForeignKey("knowledge_relationships.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("evidence_id", sa.String(64), nullable=False, index=True),
            sa.Column("source_document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("quoted_text", sa.Text(), nullable=False),
            sa.Column("source_location", sa.String(255), nullable=True),
            sa.Column("is_direct_evidence", sa.Boolean(), default=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    # 3. Create relationship_review_audits if not exists
    if "relationship_review_audits" not in existing_tables:
        op.create_table(
            "relationship_review_audits",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("relationship_id", sa.String(36), sa.ForeignKey("knowledge_relationships.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("action", sa.String(32), nullable=False, index=True),
            sa.Column("actor_user_id", sa.String(36), nullable=False, index=True),
            sa.Column("actor_name", sa.String(255), nullable=False),
            sa.Column("previous_status", sa.String(32), nullable=False),
            sa.Column("new_status", sa.String(32), nullable=False),
            sa.Column("review_notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)
    existing_tables = inspector.get_table_names()

    if "relationship_review_audits" in existing_tables:
        op.drop_table("relationship_review_audits")
    if "relationship_evidence_links" in existing_tables:
        op.drop_table("relationship_evidence_links")
