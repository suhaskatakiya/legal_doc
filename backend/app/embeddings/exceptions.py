"""Custom exceptions for embedding generation and validation."""


class EmbeddingError(Exception):
    """Base exception for embedding failures."""


class EmptyEmbeddingInputError(EmbeddingError):
    """Raised when attempting to embed empty or whitespace-only text."""


class InvalidEmbeddingDimensionError(EmbeddingError):
    """Raised when generated vectors do not match expected dimensions or contain non-finite values."""


class EmbeddingModelLoadError(EmbeddingError):
    """Raised when the configured Sentence Transformer model cannot be loaded."""
