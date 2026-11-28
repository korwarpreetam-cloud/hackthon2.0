"""create temporal facts table

Revision ID: b3c4d5e6f7a8
Revises: f4a5b6c7d8e9
Create Date: 2026-11-29 01:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b3c4d5e6f7a8'
down_revision: Union[str, Sequence[str], None] = 'f4a5b6c7d8e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'temporal_facts',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('stable_fact_id', sa.String(length=64), nullable=False),
        sa.Column('subject_entity_id', sa.String(length=64), nullable=False),
        sa.Column('subject_type', sa.String(length=32), nullable=False),
        sa.Column('predicate', sa.String(length=128), nullable=False),
        sa.Column('object_value', sa.Text(), nullable=False),
        sa.Column('numeric_value', sa.Float(), nullable=True),
        sa.Column('unit', sa.String(length=32), nullable=True),
        sa.Column('valid_from', sa.DateTime(timezone=True), nullable=False),
        sa.Column('valid_to', sa.DateTime(timezone=True), nullable=True),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('superseded_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(length=32), nullable=False, server_default='TEMPORALLY_VALID'),
        sa.Column('change_type', sa.String(length=32), nullable=False, server_default='INITIAL_ASSERTION'),
        sa.Column('change_reason', sa.Text(), nullable=True),
        sa.Column('is_retroactive', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('source_document_id', sa.String(length=36), nullable=True),
        sa.Column('source_evidence_id', sa.String(length=64), nullable=True),
        sa.Column('source_chunk_id', sa.String(length=36), nullable=True),
        sa.Column('source_document_version', sa.Integer(), nullable=True),
        sa.Column('source_document_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('validation_status', sa.String(length=32), nullable=False, server_default='SUPPORTED'),
        sa.Column('confidence_score', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('classification', sa.String(length=32), nullable=False, server_default='INTERNAL'),
        sa.Column('created_by', sa.String(length=64), nullable=False, server_default='system'),
        sa.Column('metadata_json', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['source_document_id'], ['documents.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_temporal_facts_stable_fact_id', 'temporal_facts', ['stable_fact_id'], unique=False)
    op.create_index('ix_temporal_facts_subject_entity_id', 'temporal_facts', ['subject_entity_id'], unique=False)
    op.create_index('ix_temporal_facts_subject_type', 'temporal_facts', ['subject_type'], unique=False)
    op.create_index('ix_temporal_facts_predicate', 'temporal_facts', ['predicate'], unique=False)
    op.create_index('ix_temporal_facts_valid_from', 'temporal_facts', ['valid_from'], unique=False)
    op.create_index('ix_temporal_facts_valid_to', 'temporal_facts', ['valid_to'], unique=False)
    op.create_index('ix_temporal_facts_recorded_at', 'temporal_facts', ['recorded_at'], unique=False)
    op.create_index('ix_temporal_facts_superseded_at', 'temporal_facts', ['superseded_at'], unique=False)
    op.create_index('ix_temporal_facts_status', 'temporal_facts', ['status'], unique=False)
    op.create_index('ix_temporal_facts_change_type', 'temporal_facts', ['change_type'], unique=False)
    op.create_index('ix_temporal_fact_subject_predicate', 'temporal_facts', ['subject_entity_id', 'predicate'], unique=False)
    op.create_index('ix_temporal_fact_valid_range', 'temporal_facts', ['valid_from', 'valid_to'], unique=False)
    op.create_index('ix_temporal_fact_transaction_range', 'temporal_facts', ['recorded_at', 'superseded_at'], unique=False)
    op.create_index('ix_temporal_fact_bitemporal_lookup', 'temporal_facts', ['subject_entity_id', 'valid_from', 'recorded_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_temporal_fact_bitemporal_lookup', table_name='temporal_facts')
    op.drop_index('ix_temporal_fact_transaction_range', table_name='temporal_facts')
    op.drop_index('ix_temporal_fact_valid_range', table_name='temporal_facts')
    op.drop_index('ix_temporal_fact_subject_predicate', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_change_type', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_status', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_superseded_at', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_recorded_at', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_valid_to', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_valid_from', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_predicate', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_subject_type', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_subject_entity_id', table_name='temporal_facts')
    op.drop_index('ix_temporal_facts_stable_fact_id', table_name='temporal_facts')
    op.drop_table('temporal_facts')
