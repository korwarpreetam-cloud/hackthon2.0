"""create security and chat tables

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-11-29 01:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d5e6f7a8b9'
down_revision: Union[str, Sequence[str], None] = 'b3c4d5e6f7a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. Create user_accounts table if not present
    if 'user_accounts' not in existing_tables:
        op.create_table(
            'user_accounts',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('username', sa.String(length=128), nullable=False),
            sa.Column('email', sa.String(length=255), nullable=False),
            sa.Column('password_hash', sa.String(length=255), nullable=False),
            sa.Column('full_name', sa.String(length=255), nullable=False),
            sa.Column('organization_id', sa.String(length=64), nullable=False, server_default='org-acme'),
            sa.Column('department', sa.String(length=128), nullable=True),
            sa.Column('employee_id', sa.String(length=36), nullable=True),
            sa.Column('role', sa.String(length=64), nullable=False, server_default='EMPLOYEE'),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')),
            sa.Column('custom_permissions', sa.JSON(), nullable=False),
            sa.Column('denied_permissions', sa.JSON(), nullable=False),
            sa.Column('metadata_json', sa.JSON(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('email'),
            sa.UniqueConstraint('username')
        )
        op.create_index('ix_user_accounts_username', 'user_accounts', ['username'], unique=False)
        op.create_index('ix_user_accounts_email', 'user_accounts', ['email'], unique=False)
        op.create_index('ix_user_accounts_organization_id', 'user_accounts', ['organization_id'], unique=False)
        op.create_index('ix_user_accounts_department', 'user_accounts', ['department'], unique=False)
        op.create_index('ix_user_accounts_employee_id', 'user_accounts', ['employee_id'], unique=False)
        op.create_index('ix_user_accounts_role', 'user_accounts', ['role'], unique=False)
        op.create_index('ix_user_accounts_is_active', 'user_accounts', ['is_active'], unique=False)
        op.create_index('ix_user_org_role', 'user_accounts', ['organization_id', 'role'], unique=False)
        op.create_index('ix_user_active_email', 'user_accounts', ['is_active', 'email'], unique=False)

    # 2. Create security_audit_logs table if not present
    if 'security_audit_logs' not in existing_tables:
        op.create_table(
            'security_audit_logs',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('actor_user_id', sa.String(length=64), nullable=False),
            sa.Column('actor_username', sa.String(length=128), nullable=False),
            sa.Column('actor_role', sa.String(length=64), nullable=False),
            sa.Column('organization_id', sa.String(length=64), nullable=False),
            sa.Column('action', sa.String(length=64), nullable=False),
            sa.Column('resource_type', sa.String(length=64), nullable=False),
            sa.Column('resource_id', sa.String(length=64), nullable=True),
            sa.Column('resource_classification', sa.String(length=32), nullable=False, server_default='INTERNAL'),
            sa.Column('decision', sa.String(length=16), nullable=False),
            sa.Column('reason', sa.Text(), nullable=True),
            sa.Column('ip_address', sa.String(length=64), nullable=True),
            sa.Column('metadata_json', sa.JSON(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index('ix_security_audit_logs_actor_user_id', 'security_audit_logs', ['actor_user_id'], unique=False)
        op.create_index('ix_security_audit_logs_actor_role', 'security_audit_logs', ['actor_role'], unique=False)
        op.create_index('ix_security_audit_logs_organization_id', 'security_audit_logs', ['organization_id'], unique=False)
        op.create_index('ix_security_audit_logs_action', 'security_audit_logs', ['action'], unique=False)
        op.create_index('ix_security_audit_logs_resource_type', 'security_audit_logs', ['resource_type'], unique=False)
        op.create_index('ix_security_audit_logs_resource_id', 'security_audit_logs', ['resource_id'], unique=False)
        op.create_index('ix_security_audit_logs_decision', 'security_audit_logs', ['decision'], unique=False)
        op.create_index('ix_security_audit_logs_created_at', 'security_audit_logs', ['created_at'], unique=False)
        op.create_index('ix_audit_org_action', 'security_audit_logs', ['organization_id', 'action'], unique=False)
        op.create_index('ix_audit_actor_created', 'security_audit_logs', ['actor_user_id', 'created_at'], unique=False)

    # 3. Create chat_conversations table if not present
    if 'chat_conversations' not in existing_tables:
        op.create_table(
            'chat_conversations',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=64), nullable=False),
            sa.Column('title', sa.String(length=255), nullable=False),
            sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.text('0')),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['user_accounts.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index('ix_chat_conversations_user_id', 'chat_conversations', ['user_id'], unique=False)
        op.create_index('ix_chat_conversations_organization_id', 'chat_conversations', ['organization_id'], unique=False)
        op.create_index('ix_chat_conversations_is_archived', 'chat_conversations', ['is_archived'], unique=False)

    # 4. Create chat_history_messages table if not present
    if 'chat_history_messages' not in existing_tables:
        op.create_table(
            'chat_history_messages',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('conversation_id', sa.String(length=36), nullable=False),
            sa.Column('sender_type', sa.String(length=16), nullable=False),
            sa.Column('sender_user_id', sa.String(length=64), nullable=True),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('citations_json', sa.JSON(), nullable=False),
            sa.Column('uncertainty_status', sa.String(length=64), nullable=False, server_default='CONFIDENTLY_SUPPORTED'),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['conversation_id'], ['chat_conversations.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index('ix_chat_history_messages_conversation_id', 'chat_history_messages', ['conversation_id'], unique=False)
        op.create_index('ix_chat_history_messages_created_at', 'chat_history_messages', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('chat_history_messages')
    op.drop_table('chat_conversations')
    op.drop_table('security_audit_logs')
    op.drop_table('user_accounts')
