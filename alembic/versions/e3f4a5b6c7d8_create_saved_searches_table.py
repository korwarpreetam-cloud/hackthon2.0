"""create saved searches table

Revision ID: e3f4a5b6c7d8
Revises: 0bb41fe1027a
Create Date: 2026-11-29 00:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3f4a5b6c7d8'
down_revision: Union[str, Sequence[str], None] = '0bb41fe1027a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'saved_searches',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('owner_user_id', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('query_text', sa.String(length=1000), nullable=False),
        sa.Column('search_mode', sa.String(length=50), nullable=False, server_default='HYBRID'),
        sa.Column('filters', sa.JSON(), nullable=False),
        sa.Column('sharing_scope', sa.String(length=50), nullable=False, server_default='PRIVATE'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_saved_searches_owner_user_id', 'saved_searches', ['owner_user_id'], unique=False)
    op.create_index('ix_saved_searches_sharing_scope', 'saved_searches', ['sharing_scope'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_saved_searches_sharing_scope', table_name='saved_searches')
    op.drop_index('ix_saved_searches_owner_user_id', table_name='saved_searches')
    op.drop_table('saved_searches')
