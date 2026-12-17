"""Embeddings package powered by Sentence Transformers."""

from app.embeddings.embedder import (
    EmbeddingModelProtocol,
    EmbeddingService,
    clear_embedding_model_cache,
    get_embedding_service,
    get_sentence_transformer,
)
from app.embeddings.exceptions import (
    EmbeddingError,
    EmbeddingModelLoadError,
    EmptyEmbeddingInputError,
    InvalidEmbeddingDimensionError,
)

__all__ = [
    "EmbeddingError",
    "EmbeddingModelLoadError",
    "EmbeddingModelProtocol",
    "EmbeddingService",
    "EmptyEmbeddingInputError",
    "InvalidEmbeddingDimensionError",
    "clear_embedding_model_cache",
    "get_embedding_service",
    "get_sentence_transformer",
]
