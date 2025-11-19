"""create conversations and messages tables

Revision ID: 004
Revises: 003
Create Date: 2025-01-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '004'
down_revision: Union[str, None] = '003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create conversations and messages tables for chat history."""

    # Create conversations table
    op.create_table(
        'conversations',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('platform', sa.String(length=50), nullable=False),
        sa.Column('platform_user_id', sa.String(length=255), nullable=False),
        sa.Column('platform_chat_id', sa.String(length=255), nullable=True),
        sa.Column('title', sa.String(length=255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('last_message_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.CheckConstraint("platform IN ('telegram', 'whatsapp', 'web', 'mobile', 'api')", name='chk_conv_platform')
    )

    op.create_index('idx_conversations_id', 'conversations', ['id'])
    op.create_index(
        'idx_conv_unique_with_chat',
        'conversations',
        ['project_id', 'platform', 'platform_user_id', 'platform_chat_id'],
        unique=True,
        postgresql_where=sa.text('platform_chat_id IS NOT NULL')
    )
    op.create_index(
        'idx_conv_unique_no_chat',
        'conversations',
        ['project_id', 'platform', 'platform_user_id'],
        unique=True,
        postgresql_where=sa.text('platform_chat_id IS NULL')
    )
    op.create_index('idx_conv_project_active', 'conversations', ['project_id', 'is_active'])

    # Create messages table
    op.create_table(
        'messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('sources', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('llm_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
        sa.CheckConstraint("role IN ('user', 'assistant')", name='chk_messages_role'),
        sa.CheckConstraint("length(trim(content)) > 0", name='chk_messages_content_not_empty')
    )

    op.create_index('idx_messages_id', 'messages', ['id'])
    op.create_index('idx_messages_conversation', 'messages', ['conversation_id', sa.text('created_at DESC')])
    op.create_index('idx_messages_created', 'messages', [sa.text('created_at DESC')])


def downgrade() -> None:
    """Drop conversations and messages tables."""
    op.drop_index('idx_messages_created', table_name='messages')
    op.drop_index('idx_messages_conversation', table_name='messages')
    op.drop_index('idx_messages_id', table_name='messages')
    op.drop_table('messages')

    op.drop_index('idx_conv_project_active', table_name='conversations')
    op.drop_index('idx_conv_unique_no_chat', table_name='conversations')
    op.drop_index('idx_conv_unique_with_chat', table_name='conversations')
    op.drop_index('idx_conversations_id', table_name='conversations')
    op.drop_table('conversations')
