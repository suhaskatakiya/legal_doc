"""Sentence Transformers embedding service with model caching and vector validation."""

import logging
import math
import threading
from typing import Any, Protocol

from sentence_transformers import SentenceTransformer

from app.chunking.models import DocumentChunk
from app.config import settings
from app.embeddings.exceptions import (
    EmbeddingError,
    EmbeddingModelLoadError,
    EmptyEmbeddingInputError,
    InvalidEmbeddingDimensionError,
)
from app.security.guards import SecretMaskingFilter

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())

_MODEL_CACHE: dict[tuple[str, str | None], SentenceTransformer] = {}
_MODEL_LOCK = threading.Lock()


class EmbeddingModelProtocol(Protocol):
    """Protocol for SentenceTransformer-compatible embedding models."""

    def get_embedding_dimension(self) -> int | None: ...

    def encode(
        self,
        sentences: str | list[str],
        *,
        batch_size: int = 32,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> Any: ...


def get_sentence_transformer(
    model_name: str,
    *,
    device: str | None = None,
    local_files_only: bool | None = None,
) -> SentenceTransformer:
    """Load and cache a SentenceTransformer model so it is never reloaded per request."""
    cache_key = (model_name, device)
    with _MODEL_LOCK:
        cached = _MODEL_CACHE.get(cache_key)
        if cached is not None:
            return cached
        try:
            logger.info("Loading embedding model '%s' (device=%s)", model_name, device or "auto")
            if local_files_only is True:
                model = SentenceTransformer(model_name, device=device, local_files_only=True)
            elif local_files_only is False:
                model = SentenceTransformer(model_name, device=device, local_files_only=False)
            else:
                # Prefer cached local model first to avoid unnecessary network round-trips
                try:
                    model = SentenceTransformer(model_name, device=device, local_files_only=True)
                except Exception:
                    model = SentenceTransformer(model_name, device=device)
        except Exception as exc:
            raise EmbeddingModelLoadError(
                f"Failed to load embedding model '{model_name}': {exc}"
            ) from exc
        _MODEL_CACHE[cache_key] = model
        return model


def clear_embedding_model_cache() -> None:
    """Clear cached SentenceTransformer models (mainly for test cleanup)."""
    with _MODEL_LOCK:
        _MODEL_CACHE.clear()


class EmbeddingService:
    """Generate and validate embeddings for legal document chunks and queries."""

    def __init__(
        self,
        *,
        model_name: str | None = None,
        device: str | None = None,
        batch_size: int | None = None,
        normalize_embeddings: bool | None = None,
        expected_dimension: int | None = None,
        model: EmbeddingModelProtocol | None = None,
    ) -> None:
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.device = device if device is not None else settings.EMBEDDING_DEVICE
        self.batch_size = batch_size if batch_size is not None else settings.EMBEDDING_BATCH_SIZE
        self.normalize_embeddings = (
            normalize_embeddings
            if normalize_embeddings is not None
            else settings.EMBEDDING_NORMALIZE
        )
        self.expected_dimension = (
            expected_dimension
            if expected_dimension is not None
            else settings.EMBEDDING_DIMENSION
        )
        self._injected_model = model

        if self.batch_size <= 0:
            raise ValueError("batch_size must be greater than 0.")

    @property
    def model(self) -> EmbeddingModelProtocol:
        """Return injected or cached SentenceTransformer model."""
        if self._injected_model is not None:
            return self._injected_model
        return get_sentence_transformer(self.model_name, device=self.device)

    @property
    def dimension(self) -> int:
        """Return and validate the model's embedding vector dimension."""
        if hasattr(self.model, "get_embedding_dimension"):
            dim = self.model.get_embedding_dimension()
        else:
            dim = self.model.get_sentence_embedding_dimension()  # type: ignore[attr-defined]
        if dim is None or dim <= 0:
            raise InvalidEmbeddingDimensionError(
                f"Model '{self.model_name}' reported invalid dimension: {dim}"
            )
        if self.expected_dimension is not None and dim != self.expected_dimension:
            raise InvalidEmbeddingDimensionError(
                f"Embedding dimension mismatch: expected {self.expected_dimension}, model reported {dim}."
            )
        return int(dim)

    def _validate_vector(self, vector: Any, expected_dim: int) -> list[float]:
        """Convert vector to list[float] and verify dimension and numeric finiteness."""
        values = [float(x) for x in vector]
        if len(values) != expected_dim:
            raise InvalidEmbeddingDimensionError(
                f"Vector dimension mismatch: expected {expected_dim}, got {len(values)}."
            )
        if not all(math.isfinite(x) for x in values):
            raise InvalidEmbeddingDimensionError(
                "Generated embedding vector contains non-finite values (NaN or Inf)."
            )
        return values

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Batch-embed a list of non-empty texts and validate output vectors."""
        if not texts:
            return []

        cleaned_texts: list[str] = []
        for idx, text in enumerate(texts):
            if not isinstance(text, str) or not text.strip():
                raise EmptyEmbeddingInputError(
                    f"Cannot embed empty or whitespace-only text at batch index {idx}."
                )
            cleaned_texts.append(text.strip())

        expected_dim = self.dimension
        try:
            raw_vectors = self.model.encode(
                cleaned_texts,
                batch_size=self.batch_size,
                normalize_embeddings=self.normalize_embeddings,
                show_progress_bar=False,
            )
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError(
                f"Embedding inference failed for batch of {len(cleaned_texts)} texts: {exc}"
            ) from exc

        vectors = [self._validate_vector(vec, expected_dim) for vec in raw_vectors]
        if len(vectors) != len(cleaned_texts):
            raise EmbeddingError(
                f"Expected {len(cleaned_texts)} vectors, received {len(vectors)}."
            )
        logger.debug(
            "Generated %d embeddings of dimension %d using model '%s'",
            len(vectors),
            expected_dim,
            self.model_name,
        )
        return vectors

    def embed_text(self, text: str) -> list[float]:
        """Embed a single non-empty text string."""
        if not isinstance(text, str) or not text.strip():
            raise EmptyEmbeddingInputError("Cannot embed empty or whitespace-only text.")
        return self.embed_texts([text])[0]

    def embed_query(self, query: str) -> list[float]:
        """Embed a user query using the exact same embedding model as document chunks."""
        if not isinstance(query, str) or not query.strip():
            raise EmptyEmbeddingInputError("Cannot embed empty or whitespace-only query.")
        return self.embed_text(query)

    def embed_chunks(self, chunks: list[DocumentChunk]) -> list[list[float]]:
        """Generate embeddings for a list of DocumentChunk objects in batches."""
        if not chunks:
            return []
        return self.embed_texts([chunk.text for chunk in chunks])


def get_embedding_service(
    *,
    model_name: str | None = None,
    device: str | None = None,
) -> EmbeddingService:
    """Create an EmbeddingService backed by the process-wide cached model."""
    return EmbeddingService(model_name=model_name, device=device)
