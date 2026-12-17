"""Tests for Phase 5 Sentence Transformers embedding service."""

from typing import Any

import pytest

from app.chunking import chunk_document
from app.config import PROJECT_ROOT
from app.embeddings import (
    EmbeddingModelLoadError,
    EmbeddingService,
    EmptyEmbeddingInputError,
    InvalidEmbeddingDimensionError,
    clear_embedding_model_cache,
)
from app.ingestion import ingest_document
from app.preprocessing import preprocess_document


class _FakeModel:
    """Lightweight deterministic model stub for error and caching edge-case tests."""

    def __init__(self, dim: int = 4, *, bad_values: bool = False, wrong_vec_len: bool = False) -> None:
        self._dim = dim
        self._bad_values = bad_values
        self._wrong_vec_len = wrong_vec_len
        self.encode_calls: list[int] = []

    def get_embedding_dimension(self) -> int:
        return self._dim

    def encode(
        self,
        sentences: str | list[str],
        *,
        batch_size: int = 32,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> Any:
        items = [sentences] if isinstance(sentences, str) else list(sentences)
        self.encode_calls.append(len(items))
        if self._bad_values:
            return [[float("nan")] * self._dim for _ in items]
        if self._wrong_vec_len:
            return [[0.1] * (self._dim + 1) for _ in items]
        return [[0.5] * self._dim for _ in items]


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def test_real_embedding_model_dimensions_consistency_and_caching() -> None:
    clear_embedding_model_cache()
    svc1 = EmbeddingService(expected_dimension=384)
    svc2 = EmbeddingService(expected_dimension=384)

    # Cached model instance is reused without reloading
    assert svc1.model is svc2.model
    assert svc1.dimension == 384

    text = "Either party may terminate this Agreement upon thirty (30) days prior written notice."
    doc_vec = svc1.embed_text(text)
    query_vec_same = svc1.embed_query(text)
    query_vec_related = svc1.embed_query("How many days notice are required for termination?")
    query_vec_unrelated = svc1.embed_query("Recipe for chocolate chip cookies with butter.")

    assert len(doc_vec) == 384
    assert len(query_vec_same) == 384
    # Same text embedded via document and query path produces matching vector
    assert _cosine(doc_vec, query_vec_same) > 0.999
    # Legal query matches legal clause much better than unrelated query
    assert _cosine(doc_vec, query_vec_related) > _cosine(doc_vec, query_vec_unrelated)


def test_batch_embedding_for_real_document_chunks() -> None:
    ingested = ingest_document(PROJECT_ROOT / "sample_documents" / "employment.pdf")
    preprocessed = preprocess_document(ingested)
    chunks = chunk_document(preprocessed, document_id="emp_embed_test", chunk_size=500, chunk_overlap=80)
    assert len(chunks) >= 2

    service = EmbeddingService(batch_size=2, expected_dimension=384)
    vectors = service.embed_chunks(chunks)

    assert len(vectors) == len(chunks)
    assert all(len(v) == 384 for v in vectors)


def test_empty_inputs_and_edge_cases() -> None:
    fake = _FakeModel(dim=4)
    service = EmbeddingService(model=fake, expected_dimension=4)

    assert service.embed_texts([]) == []
    assert service.embed_chunks([]) == []

    with pytest.raises(EmptyEmbeddingInputError):
        service.embed_text("")
    with pytest.raises(EmptyEmbeddingInputError):
        service.embed_text("   \n\t ")
    with pytest.raises(EmptyEmbeddingInputError):
        service.embed_query(" ")
    with pytest.raises(EmptyEmbeddingInputError):
        service.embed_texts(["valid clause", "   "])


def test_dimension_validation_and_error_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError):
        EmbeddingService(batch_size=0)

    # Expected dimension mismatch
    mismatch_svc = EmbeddingService(model=_FakeModel(dim=8), expected_dimension=4)
    with pytest.raises(InvalidEmbeddingDimensionError):
        _ = mismatch_svc.dimension

    # NaN / Inf values rejected
    nan_svc = EmbeddingService(model=_FakeModel(dim=4, bad_values=True), expected_dimension=4)
    with pytest.raises(InvalidEmbeddingDimensionError):
        nan_svc.embed_text("Liability cap clause")

    # Wrong output vector length rejected
    bad_len_svc = EmbeddingService(model=_FakeModel(dim=4, wrong_vec_len=True), expected_dimension=4)
    with pytest.raises(InvalidEmbeddingDimensionError):
        bad_len_svc.embed_text("Payment terms clause")

    # Model load failure wraps exception cleanly in EmbeddingModelLoadError
    def _failing_loader(*args: Any, **kwargs: Any) -> Any:
        raise OSError("Simulated model load error")

    clear_embedding_model_cache()
    monkeypatch.setattr("app.embeddings.embedder.SentenceTransformer", _failing_loader)
    broken_svc = EmbeddingService(model_name="nonexistent/invalid-model-xyz-123", expected_dimension=None)
    with pytest.raises(EmbeddingModelLoadError):
        _ = broken_svc.model
