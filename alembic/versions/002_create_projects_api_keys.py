"""create projects and api_keys tables

Revision ID: 002
Revises: 001
Create Date: 2025-01-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '002'
down_revision: Union[str, None] = '001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create projects and api_keys tables for multi-tenant support."""

    # Create projects table
    op.create_table(
        'projects',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
        sa.UniqueConstraint('slug'),
        sa.CheckConstraint("length(trim(name)) > 0", name='chk_projects_name_not_empty'),
        sa.CheckConstraint("length(trim(slug)) > 0", name='chk_projects_slug_not_empty'),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name='chk_projects_slug_format')
    )

    op.create_index('idx_projects_id', 'projects', ['id'])
    op.create_index('idx_projects_name', 'projects', ['name'], unique=True)
    op.create_index('idx_projects_slug', 'projects', ['slug'], unique=True)
    op.create_index('idx_projects_is_active', 'projects', ['is_active'])

    # Create api_keys table
    op.create_table(
        'api_keys',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('key_hash', sa.String(length=255), nullable=False),
        sa.Column('key_prefix', sa.String(length=12), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('rate_limit_override', sa.Integer(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.CheckConstraint("length(trim(name)) > 0", name='chk_api_keys_name_not_empty'),
        sa.CheckConstraint("length(trim(key_hash)) > 0", name='chk_api_keys_key_hash_not_empty'),
        sa.CheckConstraint("length(trim(key_prefix)) > 0", name='chk_api_keys_key_prefix_not_empty'),
        sa.CheckConstraint("rate_limit_override IS NULL OR rate_limit_override > 0", name='chk_api_keys_rate_limit_positive')
    )

    op.create_index('idx_api_keys_id', 'api_keys', ['id'])
    op.create_index('idx_api_keys_key_prefix', 'api_keys', ['key_prefix'])
    op.create_index('idx_api_keys_project_active', 'api_keys', ['project_id', 'is_active'])
    op.create_index('idx_api_keys_expires_at', 'api_keys', ['expires_at'], postgresql_where=sa.text('expires_at IS NOT NULL'))


def downgrade() -> None:
    """Drop projects and api_keys tables."""
    op.drop_index('idx_api_keys_expires_at', table_name='api_keys')
    op.drop_index('idx_api_keys_project_active', table_name='api_keys')
    op.drop_index('idx_api_keys_key_prefix', table_name='api_keys')
    op.drop_index('idx_api_keys_id', table_name='api_keys')
    op.drop_table('api_keys')

    op.drop_index('idx_projects_is_active', table_name='projects')
    op.drop_index('idx_projects_slug', table_name='projects')
    op.drop_index('idx_projects_name', table_name='projects')
    op.drop_index('idx_projects_id', table_name='projects')
    op.drop_table('projects')
