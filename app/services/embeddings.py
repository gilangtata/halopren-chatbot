"""
Embedding Generation Service

Handles vector embedding generation for text chunks using sentence-transformers.

Features:
- Multiple embedding models support
- Batch processing for efficiency
- Caching for performance
- Model management and selection
- GPU acceleration support (if available)
"""

import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum
import time

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class EmbeddingModel(str, Enum):
    """Supported embedding models."""
    # Small, fast models (384 dimensions)
    MINILM_L6 = "sentence-transformers/all-MiniLM-L6-v2"  # 384d, 80MB, very fast
    MINILM_L12 = "sentence-transformers/all-MiniLM-L12-v2"  # 384d, 120MB, fast

    # Medium quality models (768 dimensions)
    MPNET_BASE = "sentence-transformers/all-mpnet-base-v2"  # 768d, 420MB, balanced
    DISTILROBERTA = "sentence-transformers/all-distilroberta-v1"  # 768d, 290MB

    # High quality models (1024 dimensions)
    INSTRUCTOR_LARGE = "hkunlp/instructor-large"  # 768d, specialized for instructions

    # Default model for general use
    DEFAULT = MINILM_L6


@dataclass
class EmbeddingConfig:
    """Configuration for embedding generation."""
    model_name: str = EmbeddingModel.DEFAULT.value
    batch_size: int = 32  # Number of texts to process in one batch
    max_seq_length: int = 512  # Maximum sequence length for model
    normalize_embeddings: bool = True  # Normalize to unit vectors
    show_progress_bar: bool = False  # Show progress during batch processing
    device: Optional[str] = None  # 'cuda', 'cpu', or None for auto-detect


@dataclass
class EmbeddingResult:
    """Result of embedding generation."""
    embedding: np.ndarray
    model_name: str
    dimensions: int
    processing_time_ms: float
    metadata: Dict[str, Any]


@dataclass
class BatchEmbeddingResult:
    """Result of batch embedding generation."""
    embeddings: List[np.ndarray]
    model_name: str
    dimensions: int
    total_texts: int
    processing_time_ms: float
    avg_time_per_text_ms: float


class EmbeddingService:
    """
    Service for generating text embeddings using sentence-transformers.

    This service provides:
    - Single and batch embedding generation
    - Multiple model support
    - Caching for performance
    - GPU acceleration if available
    """

    def __init__(self, config: Optional[EmbeddingConfig] = None):
        """
        Initialize embedding service.

        Args:
            config: Embedding configuration (uses defaults if not provided)
        """
        self.config = config or EmbeddingConfig()
        self.logger = logging.getLogger(f"{__name__}.EmbeddingService")

        # Model cache
        self._model: Optional[SentenceTransformer] = None
        self._current_model_name: Optional[str] = None

        # Stats
        self.total_embeddings_generated = 0
        self.total_processing_time_ms = 0.0

    @property
    def model_name(self) -> str:
        """Get the current model name."""
        return self._current_model_name or self.config.model_name

    def get_model(self, model_name: Optional[str] = None) -> SentenceTransformer:
        """
        Get or load embedding model.

        Args:
            model_name: Model name to load (uses config default if not provided)

        Returns:
            SentenceTransformer model instance
        """
        model_name = model_name or self.config.model_name

        # Return cached model if already loaded
        if self._model is not None and self._current_model_name == model_name:
            return self._model

        # Load new model
        self.logger.info(f"Loading embedding model: {model_name}")
        start_time = time.time()

        try:
            model = SentenceTransformer(
                model_name,
                device=self.config.device
            )

            # Configure model
            if self.config.max_seq_length:
                model.max_seq_length = self.config.max_seq_length

            load_time = (time.time() - start_time) * 1000
            self.logger.info(f"Model loaded in {load_time:.2f}ms on device: {model.device}")

            # Cache model
            self._model = model
            self._current_model_name = model_name

            return model

        except Exception as e:
            self.logger.error(f"Failed to load model {model_name}: {e}")
            raise

    def generate_embedding(
        self,
        text: str,
        model_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embedding for a single text.

        Args:
            text: Text to embed
            model_name: Model to use (uses config default if not provided)
            metadata: Optional metadata to include in result

        Returns:
            EmbeddingResult with embedding vector and metadata
        """
        if not text or not text.strip():
            raise ValueError("Text cannot be empty")

        start_time = time.time()
        model = self.get_model(model_name)

        # Generate embedding
        embedding = model.encode(
            text,
            normalize_embeddings=self.config.normalize_embeddings,
            show_progress_bar=False,
            convert_to_numpy=True
        )

        processing_time_ms = (time.time() - start_time) * 1000

        # Update stats
        self.total_embeddings_generated += 1
        self.total_processing_time_ms += processing_time_ms

        self.logger.debug(
            f"Generated embedding: {embedding.shape} dimensions, "
            f"{processing_time_ms:.2f}ms"
        )

        return EmbeddingResult(
            embedding=embedding,
            model_name=model_name or self.config.model_name,
            dimensions=len(embedding),
            processing_time_ms=processing_time_ms,
            metadata=metadata or {}
        )

    def generate_embeddings_batch(
        self,
        texts: List[str],
        model_name: Optional[str] = None,
        batch_size: Optional[int] = None
    ) -> BatchEmbeddingResult:
        """
        Generate embeddings for multiple texts in batch.

        This is much more efficient than calling generate_embedding multiple times.

        Args:
            texts: List of texts to embed
            model_name: Model to use (uses config default if not provided)
            batch_size: Batch size (uses config default if not provided)

        Returns:
            BatchEmbeddingResult with embeddings and statistics
        """
        if not texts:
            raise ValueError("Texts list cannot be empty")

        # Filter out empty texts
        valid_texts = [t for t in texts if t and t.strip()]
        if not valid_texts:
            raise ValueError("All texts are empty")

        batch_size = batch_size or self.config.batch_size
        start_time = time.time()

        model = self.get_model(model_name)

        self.logger.info(
            f"Generating embeddings for {len(valid_texts)} texts "
            f"(batch_size={batch_size})"
        )

        # Generate embeddings in batch
        embeddings = model.encode(
            valid_texts,
            batch_size=batch_size,
            normalize_embeddings=self.config.normalize_embeddings,
            show_progress_bar=self.config.show_progress_bar,
            convert_to_numpy=True
        )

        processing_time_ms = (time.time() - start_time) * 1000
        avg_time_ms = processing_time_ms / len(valid_texts)

        # Update stats
        self.total_embeddings_generated += len(valid_texts)
        self.total_processing_time_ms += processing_time_ms

        self.logger.info(
            f"Batch embedding complete: {len(valid_texts)} texts, "
            f"{processing_time_ms:.2f}ms total, {avg_time_ms:.2f}ms avg"
        )

        return BatchEmbeddingResult(
            embeddings=embeddings.tolist() if isinstance(embeddings, np.ndarray) else embeddings,
            model_name=model_name or self.config.model_name,
            dimensions=len(embeddings[0]) if len(embeddings) > 0 else 0,
            total_texts=len(valid_texts),
            processing_time_ms=processing_time_ms,
            avg_time_per_text_ms=avg_time_ms
        )

    def compute_similarity(
        self,
        embedding1: np.ndarray,
        embedding2: np.ndarray,
        metric: str = "cosine"
    ) -> float:
        """
        Compute similarity between two embeddings.

        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector
            metric: Similarity metric ('cosine', 'dot', 'euclidean')

        Returns:
            Similarity score
        """
        if metric == "cosine":
            # Cosine similarity
            dot_product = np.dot(embedding1, embedding2)
            norm1 = np.linalg.norm(embedding1)
            norm2 = np.linalg.norm(embedding2)
            return dot_product / (norm1 * norm2)

        elif metric == "dot":
            # Dot product (assumes normalized embeddings)
            return np.dot(embedding1, embedding2)

        elif metric == "euclidean":
            # Euclidean distance (lower is more similar)
            return -np.linalg.norm(embedding1 - embedding2)

        else:
            raise ValueError(f"Unknown similarity metric: {metric}")

    def get_model_info(self, model_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Get information about the embedding model.

        Args:
            model_name: Model name (uses current model if not provided)

        Returns:
            Dict with model information
        """
        model = self.get_model(model_name)

        return {
            "model_name": model_name or self.config.model_name,
            "dimensions": model.get_sentence_embedding_dimension(),
            "max_seq_length": model.max_seq_length,
            "device": str(model.device),
            "pooling_mode": str(model._first_module().pooling_mode) if hasattr(model, '_first_module') else "unknown"
        }

    def get_stats(self) -> Dict[str, Any]:
        """Get service statistics."""
        avg_time = (
            self.total_processing_time_ms / self.total_embeddings_generated
            if self.total_embeddings_generated > 0
            else 0.0
        )

        return {
            "total_embeddings_generated": self.total_embeddings_generated,
            "total_processing_time_ms": self.total_processing_time_ms,
            "avg_time_per_embedding_ms": avg_time,
            "current_model": self._current_model_name,
            "model_info": self.get_model_info() if self._model else None
        }

    def clear_cache(self):
        """Clear cached model to free memory."""
        self.logger.info("Clearing embedding model cache")
        self._model = None
        self._current_model_name = None


# Singleton instance
_embedding_service_instance: Optional[EmbeddingService] = None


def get_embedding_service(config: Optional[EmbeddingConfig] = None) -> EmbeddingService:
    """
    Get embedding service instance.

    Args:
        config: Optional configuration (uses default if not provided)

    Returns:
        EmbeddingService instance
    """
    global _embedding_service_instance
    if _embedding_service_instance is None or config is not None:
        _embedding_service_instance = EmbeddingService(config)
    return _embedding_service_instance


def get_available_models() -> List[Dict[str, Any]]:
    """
    Get list of available embedding models with metadata.

    Returns:
        List of model information dictionaries
    """
    return [
        {
            "name": EmbeddingModel.MINILM_L6.value,
            "dimensions": 384,
            "size_mb": 80,
            "speed": "very_fast",
            "quality": "good",
            "recommended_for": "general_purpose, low_latency"
        },
        {
            "name": EmbeddingModel.MINILM_L12.value,
            "dimensions": 384,
            "size_mb": 120,
            "speed": "fast",
            "quality": "good",
            "recommended_for": "general_purpose"
        },
        {
            "name": EmbeddingModel.MPNET_BASE.value,
            "dimensions": 768,
            "size_mb": 420,
            "speed": "medium",
            "quality": "excellent",
            "recommended_for": "high_quality, production"
        },
        {
            "name": EmbeddingModel.DISTILROBERTA.value,
            "dimensions": 768,
            "size_mb": 290,
            "speed": "medium",
            "quality": "very_good",
            "recommended_for": "balanced_performance"
        },
    ]
