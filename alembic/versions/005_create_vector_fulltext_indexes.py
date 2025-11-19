"""create vector and full-text search indexes

Revision ID: 005
Revises: 004
Create Date: 2025-01-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '005'
down_revision: Union[str, None] = '004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create HNSW vector index and full-text search capabilities."""

    # Add tsvector column for full-text search (auto-generated from chunk_text)
    op.execute("""
        ALTER TABLE chunks
        ADD COLUMN tsv tsvector
        GENERATED ALWAYS AS (to_tsvector('english', chunk_text)) STORED
    """)

    # Create GIN index for full-text search (BM25-style keyword search)
    op.create_index(
        'idx_chunks_tsv',
        'chunks',
        ['tsv'],
        postgresql_using='gin'
    )

    # Create HNSW index for vector similarity search (semantic search)
    # Using cosine distance operator for text embeddings
    op.execute("""
        CREATE INDEX idx_chunks_embedding_hnsw
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)


def downgrade() -> None:
    """Drop vector and full-text search indexes."""
    # Drop HNSW vector index
    op.drop_index('idx_chunks_embedding_hnsw', table_name='chunks')

    # Drop GIN full-text search index
    op.drop_index('idx_chunks_tsv', table_name='chunks')

    # Drop tsvector column
    op.execute('ALTER TABLE chunks DROP COLUMN tsv')
