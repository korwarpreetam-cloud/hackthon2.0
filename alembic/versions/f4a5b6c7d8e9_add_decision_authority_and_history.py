"""add decision authority and history

Revision ID: f4a5b6c7d8e9
Revises: e3f4a5b6c7d8
Create Date: 2026-11-29 00:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4a5b6c7d8e9'
down_revision: Union[str, Sequence[str], None] = 'e3f4a5b6c7d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create decision_history table
    op.create_table(
        'decision_history',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('decision_id', sa.String(length=64), nullable=False),
        sa.Column('previous_status', sa.String(length=64), nullable=True),
        sa.Column('new_status', sa.String(length=64), nullable=False),
        sa.Column('transition_reason', sa.Text(), nullable=False),
        sa.Column('actor_id', sa.String(length=64), nullable=True),
        sa.Column('actor_role', sa.String(length=64), nullable=True),
        sa.Column('authority_status', sa.String(length=64), nullable=True),
        sa.Column('evidence_id', sa.String(length=64), nullable=True),
        sa.Column('source_document_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('metadata_json', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_decision_history_decision_id', 'decision_history', ['decision_id'], unique=False)
    op.create_index('ix_decision_history_new_status', 'decision_history', ['new_status'], unique=False)
    op.create_index('ix_decision_history_dec_created', 'decision_history', ['decision_id', 'created_at'], unique=False)

    # 2. Add columns to canonical_decisions
    with op.batch_alter_table('canonical_decisions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('category', sa.String(length=64), nullable=True, server_default='GENERAL'))
        batch_op.add_column(sa.Column('project_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('department', sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column('approver_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('authority_status', sa.String(length=64), nullable=False, server_default='UNKNOWN_AUTHORITY'))
        batch_op.add_column(sa.Column('decision_status', sa.String(length=64), nullable=False, server_default='PROPOSED'))
        batch_op.add_column(sa.Column('decision_conditions', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.add_column(sa.Column('proposed_amount', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('approved_amount', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('currency', sa.String(length=16), nullable=False, server_default='INR'))
        batch_op.add_column(sa.Column('effective_date', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('revocation_date', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('superseded_by_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('confidence_status', sa.String(length=64), nullable=False, server_default='CONFIDENTLY_SUPPORTED'))
        batch_op.add_column(sa.Column('evidence_status', sa.String(length=64), nullable=False, server_default='SUPPORTED'))
        batch_op.add_column(sa.Column('source_document_id', sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column('supporting_evidence_ids', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.add_column(sa.Column('contradicting_evidence_ids', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.create_index('ix_canonical_decisions_project_id', ['project_id'], unique=False)
        batch_op.create_index('ix_canonical_decisions_approver_id', ['approver_id'], unique=False)
        batch_op.create_index('ix_canonical_decisions_decision_status', ['decision_status'], unique=False)
        batch_op.create_index('ix_canonical_decisions_source_document_id', ['source_document_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('canonical_decisions', schema=None) as batch_op:
        batch_op.drop_index('ix_canonical_decisions_source_document_id')
        batch_op.drop_index('ix_canonical_decisions_decision_status')
        batch_op.drop_index('ix_canonical_decisions_approver_id')
        batch_op.drop_index('ix_canonical_decisions_project_id')
        batch_op.drop_column('contradicting_evidence_ids')
        batch_op.drop_column('supporting_evidence_ids')
        batch_op.drop_column('source_document_id')
        batch_op.drop_column('evidence_status')
        batch_op.drop_column('confidence_status')
        batch_op.drop_column('superseded_by_id')
        batch_op.drop_column('revocation_date')
        batch_op.drop_column('effective_date')
        batch_op.drop_column('currency')
        batch_op.drop_column('approved_amount')
        batch_op.drop_column('proposed_amount')
        batch_op.drop_column('decision_conditions')
        batch_op.drop_column('decision_status')
        batch_op.drop_column('authority_status')
        batch_op.drop_column('approver_id')
        batch_op.drop_column('department')
        batch_op.drop_column('project_id')
        batch_op.drop_column('category')

    op.drop_index('ix_decision_history_dec_created', table_name='decision_history')
    op.drop_index('ix_decision_history_new_status', table_name='decision_history')
    op.drop_index('ix_decision_history_decision_id', table_name='decision_history')
    op.drop_table('decision_history')
