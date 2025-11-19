"""
Semantic Chunking Service

Implements intelligent text chunking strategies for RAG systems:
- Semantic chunking with configurable token limits
- Overlap for context preservation
- Multiple chunking strategies
- Boundary detection (sentences, paragraphs)

Default configuration: 500-1000 tokens per chunk, 50-100 token overlap
"""

import logging
import re
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
from enum import Enum

import tiktoken
from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
    TokenTextSplitter,
)

logger = logging.getLogger(__name__)


class ChunkingStrategy(str, Enum):
    """Available chunking strategies."""
    SEMANTIC = "semantic"  # Respects semantic boundaries (sentences, paragraphs)
    FIXED_TOKEN = "fixed_token"  # Fixed token-based chunking
    RECURSIVE = "recursive"  # Recursive character-based with separators
    SENTENCE = "sentence"  # Sentence-based chunking


@dataclass
class ChunkConfig:
    """Configuration for text chunking."""
    strategy: ChunkingStrategy = ChunkingStrategy.SEMANTIC
    chunk_size: int = 750  # Target tokens per chunk (500-1000 range)
    chunk_overlap: int = 75  # Overlap tokens (50-100 range)
    min_chunk_size: int = 100  # Minimum chunk size
    max_chunk_size: int = 1000  # Maximum chunk size
    encoding_name: str = "cl100k_base"  # tiktoken encoding (GPT-4, GPT-3.5)
    separators: List[str] = None  # Custom separators for recursive splitting

    def __post_init__(self):
        """Validate configuration."""
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Overlap must be less than chunk size")
        if self.min_chunk_size > self.chunk_size:
            raise ValueError("Min chunk size cannot exceed chunk size")
        if self.chunk_size > self.max_chunk_size:
            raise ValueError("Chunk size cannot exceed max chunk size")

        # Default separators for recursive splitting
        if self.separators is None:
            self.separators = [
                "\n\n",  # Paragraphs
                "\n",    # Lines
                ". ",    # Sentences
                "! ",
                "? ",
                "; ",
                ": ",
                ", ",    # Clauses
                " ",     # Words
                ""       # Characters
            ]


@dataclass
class TextChunk:
    """Represents a single text chunk."""
    chunk_id: str
    text: str
    token_count: int
    char_count: int
    start_char: int
    end_char: int
    metadata: Dict[str, Any]


@dataclass
class ChunkingResult:
    """Result of text chunking operation."""
    chunks: List[TextChunk]
    total_chunks: int
    total_tokens: int
    total_chars: int
    strategy_used: str
    config: ChunkConfig


class SemanticChunker:
    """
    Semantic text chunker for RAG systems.

    Implements multiple chunking strategies with intelligent boundary detection
    to preserve semantic meaning and context.
    """

    def __init__(self, config: Optional[ChunkConfig] = None):
        """
        Initialize semantic chunker.

        Args:
            config: Chunking configuration (uses defaults if not provided)
        """
        self.config = config or ChunkConfig()
        self.logger = logging.getLogger(f"{__name__}.SemanticChunker")

        # Initialize tiktoken encoder
        try:
            self.tokenizer = tiktoken.get_encoding(self.config.encoding_name)
        except Exception as e:
            self.logger.warning(f"Failed to load encoding {self.config.encoding_name}, using cl100k_base: {e}")
            self.tokenizer = tiktoken.get_encoding("cl100k_base")

    def chunk_text(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ChunkingResult:
        """
        Chunk text using configured strategy.

        Args:
            text: Text to chunk
            metadata: Optional metadata to attach to chunks

        Returns:
            ChunkingResult with chunks and statistics
        """
        if not text or not text.strip():
            return ChunkingResult(
                chunks=[],
                total_chunks=0,
                total_tokens=0,
                total_chars=0,
                strategy_used=self.config.strategy.value,
                config=self.config
            )

        metadata = metadata or {}

        # Choose chunking strategy
        if self.config.strategy == ChunkingStrategy.SEMANTIC:
            chunks = self._chunk_semantic(text, metadata)
        elif self.config.strategy == ChunkingStrategy.FIXED_TOKEN:
            chunks = self._chunk_fixed_token(text, metadata)
        elif self.config.strategy == ChunkingStrategy.RECURSIVE:
            chunks = self._chunk_recursive(text, metadata)
        elif self.config.strategy == ChunkingStrategy.SENTENCE:
            chunks = self._chunk_sentence(text, metadata)
        else:
            raise ValueError(f"Unknown chunking strategy: {self.config.strategy}")

        # Calculate statistics
        total_tokens = sum(chunk.token_count for chunk in chunks)
        total_chars = sum(chunk.char_count for chunk in chunks)

        return ChunkingResult(
            chunks=chunks,
            total_chunks=len(chunks),
            total_tokens=total_tokens,
            total_chars=total_chars,
            strategy_used=self.config.strategy.value,
            config=self.config
        )

    def _chunk_semantic(self, text: str, metadata: Dict[str, Any]) -> List[TextChunk]:
        """
        Semantic chunking that respects sentence and paragraph boundaries.

        This is the recommended strategy for RAG systems as it preserves
        semantic meaning and context.
        """
        self.logger.info("Using semantic chunking strategy")

        # Use recursive character splitter with semantic separators
        splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name=self.config.encoding_name,
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            separators=self.config.separators,
            keep_separator=True,
            is_separator_regex=False,
        )

        # Split text
        text_chunks = splitter.split_text(text)

        # Create TextChunk objects
        chunks = []
        current_pos = 0

        for idx, chunk_text in enumerate(text_chunks):
            # Find actual position in original text
            start_pos = text.find(chunk_text, current_pos)
            if start_pos == -1:
                # Fallback if exact match not found
                start_pos = current_pos

            end_pos = start_pos + len(chunk_text)
            current_pos = start_pos + len(chunk_text)

            # Count tokens
            token_count = len(self.tokenizer.encode(chunk_text))

            # Skip chunks that are too small
            if token_count < self.config.min_chunk_size and len(text_chunks) > 1:
                self.logger.debug(f"Skipping small chunk {idx}: {token_count} tokens")
                continue

            chunk = TextChunk(
                chunk_id=f"chunk_{idx}",
                text=chunk_text.strip(),
                token_count=token_count,
                char_count=len(chunk_text),
                start_char=start_pos,
                end_char=end_pos,
                metadata={
                    **metadata,
                    "chunk_index": idx,
                    "chunking_strategy": "semantic"
                }
            )
            chunks.append(chunk)

        return chunks

    def _chunk_fixed_token(self, text: str, metadata: Dict[str, Any]) -> List[TextChunk]:
        """Fixed token-based chunking with overlap."""
        self.logger.info("Using fixed token chunking strategy")

        splitter = TokenTextSplitter.from_tiktoken_encoder(
            encoding_name=self.config.encoding_name,
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
        )

        text_chunks = splitter.split_text(text)

        chunks = []
        current_pos = 0

        for idx, chunk_text in enumerate(text_chunks):
            start_pos = text.find(chunk_text, current_pos)
            if start_pos == -1:
                start_pos = current_pos

            end_pos = start_pos + len(chunk_text)
            current_pos = start_pos + len(chunk_text)

            token_count = len(self.tokenizer.encode(chunk_text))

            chunk = TextChunk(
                chunk_id=f"chunk_{idx}",
                text=chunk_text.strip(),
                token_count=token_count,
                char_count=len(chunk_text),
                start_char=start_pos,
                end_char=end_pos,
                metadata={
                    **metadata,
                    "chunk_index": idx,
                    "chunking_strategy": "fixed_token"
                }
            )
            chunks.append(chunk)

        return chunks

    def _chunk_recursive(self, text: str, metadata: Dict[str, Any]) -> List[TextChunk]:
        """Recursive character-based chunking."""
        self.logger.info("Using recursive chunking strategy")

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.config.chunk_size * 4,  # Approximate chars from tokens
            chunk_overlap=self.config.chunk_overlap * 4,
            separators=self.config.separators,
            keep_separator=True,
            is_separator_regex=False,
        )

        text_chunks = splitter.split_text(text)

        chunks = []
        current_pos = 0

        for idx, chunk_text in enumerate(text_chunks):
            start_pos = text.find(chunk_text, current_pos)
            if start_pos == -1:
                start_pos = current_pos

            end_pos = start_pos + len(chunk_text)
            current_pos = start_pos + len(chunk_text)

            token_count = len(self.tokenizer.encode(chunk_text))

            chunk = TextChunk(
                chunk_id=f"chunk_{idx}",
                text=chunk_text.strip(),
                token_count=token_count,
                char_count=len(chunk_text),
                start_char=start_pos,
                end_char=end_pos,
                metadata={
                    **metadata,
                    "chunk_index": idx,
                    "chunking_strategy": "recursive"
                }
            )
            chunks.append(chunk)

        return chunks

    def _chunk_sentence(self, text: str, metadata: Dict[str, Any]) -> List[TextChunk]:
        """Sentence-based chunking."""
        self.logger.info("Using sentence chunking strategy")

        # Split into sentences
        sentences = self._split_sentences(text)

        chunks = []
        current_chunk = []
        current_tokens = 0
        current_start = 0
        chunk_idx = 0

        for sentence in sentences:
            sentence_tokens = len(self.tokenizer.encode(sentence))

            # If adding this sentence exceeds chunk size, create new chunk
            if current_tokens + sentence_tokens > self.config.chunk_size and current_chunk:
                # Create chunk from accumulated sentences
                chunk_text = " ".join(current_chunk)
                chunk = TextChunk(
                    chunk_id=f"chunk_{chunk_idx}",
                    text=chunk_text.strip(),
                    token_count=current_tokens,
                    char_count=len(chunk_text),
                    start_char=current_start,
                    end_char=current_start + len(chunk_text),
                    metadata={
                        **metadata,
                        "chunk_index": chunk_idx,
                        "chunking_strategy": "sentence"
                    }
                )
                chunks.append(chunk)

                # Handle overlap: keep last sentence(s) for context
                overlap_sentences = []
                overlap_tokens = 0
                for s in reversed(current_chunk):
                    s_tokens = len(self.tokenizer.encode(s))
                    if overlap_tokens + s_tokens <= self.config.chunk_overlap:
                        overlap_sentences.insert(0, s)
                        overlap_tokens += s_tokens
                    else:
                        break

                current_chunk = overlap_sentences
                current_tokens = overlap_tokens
                current_start = current_start + len(chunk_text)
                chunk_idx += 1

            current_chunk.append(sentence)
            current_tokens += sentence_tokens

        # Add final chunk
        if current_chunk:
            chunk_text = " ".join(current_chunk)
            chunk = TextChunk(
                chunk_id=f"chunk_{chunk_idx}",
                text=chunk_text.strip(),
                token_count=current_tokens,
                char_count=len(chunk_text),
                start_char=current_start,
                end_char=current_start + len(chunk_text),
                metadata={
                    **metadata,
                    "chunk_index": chunk_idx,
                    "chunking_strategy": "sentence"
                }
            )
            chunks.append(chunk)

        return chunks

    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Simple sentence splitter (could be enhanced with nltk or spacy)
        sentence_endings = re.compile(r'(?<=[.!?])\s+(?=[A-Z])')
        sentences = sentence_endings.split(text)
        return [s.strip() for s in sentences if s.strip()]

    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return len(self.tokenizer.encode(text))


# Singleton instance
_chunker_instance: Optional[SemanticChunker] = None


def get_chunker(config: Optional[ChunkConfig] = None) -> SemanticChunker:
    """
    Get semantic chunker instance.

    Args:
        config: Optional configuration (uses default if not provided)

    Returns:
        SemanticChunker instance
    """
    global _chunker_instance
    if _chunker_instance is None or config is not None:
        _chunker_instance = SemanticChunker(config)
    return _chunker_instance
