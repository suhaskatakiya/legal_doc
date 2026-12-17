"""Tests for Phase 8 Cross-Encoder reranking and HybridRetriever integration."""

import logging
import math
from pathlib import Path
from typing import Any

import pymupdf
import pytest

from app.chunking import chunk_document
from app.embeddings import EmbeddingService
from app.ingestion import ingest_document
from app.preprocessing import preprocess_document
from app.reranking import (
    CrossEncoderReranker,
    InvalidRerankerInputError,
    InvalidRerankScoreError,
    RerankerModelLoadError,
    RerankingError,
    clear_reranker_model_cache,
    get_cross_encoder,
)
from app.retrieval import (
    BM25Retriever,
    HybridRetriever,
    RetrievalAuthContext,
    RetrievalAuthorizationError,
    RetrievedChunk,
    SemanticRetriever,
)
from app.vectorstore import QdrantVectorStore


class _StubCrossEncoder:
    """Deterministic Cross-Encoder stub scoring query-chunk keyword overlap."""

    def __init__(
        self,
        *,
        fixed_scores: list[float] | None = None,
        wrong_count: bool = False,
        raise_on_predict: bool = False,
    ) -> None:
        self.fixed_scores = fixed_scores
        self.wrong_count = wrong_count
        self.raise_on_predict = raise_on_predict
        self.batch_calls: list[int] = []

    def predict(
        self,
        sentences: list[tuple[str, str]],
        *,
        batch_size: int = 16,
        show_progress_bar: bool = False,
    ) -> list[float]:
        self.batch_calls.append(len(sentences))
        if self.raise_on_predict:
            raise RuntimeError(r"Internal error at C:\secret\path\model.bin")
        if self.wrong_count:
            return [0.5] * max(0, len(sentences) - 1)
        if self.fixed_scores is not None:
            return list(self.fixed_scores[: len(sentences)])

        scores: list[float] = []
        for query, doc_text in sentences:
            q_words = set(query.lower().split())
            d_lower = doc_text.lower()
            overlap = sum(1.0 for w in q_words if w in d_lower)
            # Boost exact phrase matches strongly to test rerank reordering
            bonus = 5.0 if "thirty (30) days" in d_lower and "notice" in query.lower() else 0.0
            scores.append(overlap + bonus)
        return scores


class _SimpleConceptModel:
    """Fast deterministic 4-D embedder for Hybrid + Reranker integration tests."""

    _AXES = (
        ("terminat", "notice"),
        ("salary", "compensation", "pay"),
        ("confident", "secret", "nda"),
        ("govern", "law", "california"),
    )

    def get_embedding_dimension(self) -> int:
        return len(self._AXES)

    def encode(
        self,
        sentences: str | list[str],
        *,
        batch_size: int = 32,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> list[list[float]]:
        items = [sentences] if isinstance(sentences, str) else list(sentences)
        out: list[list[float]] = []
        for text in items:
            low = text.lower()
            vec = [0.1 + sum(1.0 for kw in group if kw in low) for group in self._AXES]
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


def _make_chunk(
    chunk_id: str,
    text: str,
    *,
    user_id: str = "user_alice",
    document_id: str = "doc_1",
    page_number: int | None = 2,
    section_heading: str | None = "4. TERMINATION",
    semantic_score: float = 0.75,
    semantic_rank: int = 1,
    bm25_score: float = 2.5,
    bm25_rank: int = 2,
    rrf_score: float = 0.032,
) -> RetrievedChunk:
    return RetrievedChunk(
        point_id=f"pt_{chunk_id}",
        chunk_id=chunk_id,
        document_id=document_id,
        user_id=user_id,
        text=text,
        raw_text=f"RAW::{text}",
        filename="contract.pdf",
        file_type="pdf",
        page_number=page_number,
        page_numbers=[page_number] if page_number else [],
        page_locator=f"Page {page_number}" if page_number else "Paragraph 1",
        paragraph_start=1,
        paragraph_end=2,
        section_heading=section_heading,
        clause_numbers=["4."],
        chunk_index=0,
        retrieval_method="hybrid",
        score=rrf_score,
        semantic_score=semantic_score,
        semantic_rank=semantic_rank,
        bm25_score=bm25_score,
        bm25_rank=bm25_rank,
        rrf_score=rrf_score,
        is_untrusted_evidence=True,
        metadata={"source": "test"},
    )


def test_model_loading_cache_reuse_and_load_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[str] = []

    class _FakeLoadedModel:
        def __init__(self, model_name: str, **kwargs: Any) -> None:
            created.append(model_name)

        def predict(self, sentences: list[tuple[str, str]], **kwargs: Any) -> list[float]:
            return [0.5 for _ in sentences]

    clear_reranker_model_cache()
    monkeypatch.setattr("app.reranking.reranker.CrossEncoder", _FakeLoadedModel)

    m1 = get_cross_encoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    m2 = get_cross_encoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    assert m1 is m2
    assert len(created) == 1

    # Model load failure wraps safely without leaking filesystem paths
    def _broken_loader(*args: Any, **kwargs: Any) -> Any:
        raise OSError(r"Failed opening C:\internal\secret\weights.safetensors")

    clear_reranker_model_cache()
    monkeypatch.setattr("app.reranking.reranker.CrossEncoder", _broken_loader)
    reranker = CrossEncoderReranker(model_name="broken/model", enabled=True)
    with pytest.raises(RerankerModelLoadError) as exc_info:
        _ = reranker.model
    assert r"C:\internal" not in str(exc_info.value)
    assert "weights.safetensors" not in str(exc_info.value)


def test_batch_scoring_ordering_top_n_and_metadata_preservation() -> None:
    stub = _StubCrossEncoder()
    reranker = CrossEncoderReranker(model=stub, batch_size=2, enabled=True)

    chunks = [
        _make_chunk("c0", "General preamble and definitions.", semantic_score=0.90, semantic_rank=1, rrf_score=0.050),
        _make_chunk("c1", "Payment is due within 15 days.", semantic_score=0.80, semantic_rank=2, rrf_score=0.040),
        _make_chunk(
            "c2",
            "Either party may terminate upon thirty (30) days prior written notice.",
            page_number=2,
            section_heading="4. TERMINATION",
            semantic_score=0.70,
            semantic_rank=3,
            bm25_score=3.1,
            bm25_rank=1,
            rrf_score=0.035,
        ),
        _make_chunk("c3", "Governing law is California.", semantic_score=0.60, semantic_rank=4, rrf_score=0.020),
        _make_chunk("c4", "Notice address for termination delivery.", semantic_score=0.50, semantic_rank=5, rrf_score=0.015),
    ]

    reranked = reranker.rerank(
        "How many days notice to terminate?",
        chunks,
        top_n=2,
        authorized_user="user_alice",
    )

    # 5 chunks with batch_size=2 -> 3 batch calls (2, 2, 1)
    assert stub.batch_calls == [2, 2, 1]
    assert len(reranked) == 2

    # c2 wins on relevance despite lower initial RRF score
    top = reranked[0]
    assert top.chunk_id == "c2"
    assert top.rerank_rank == 1
    assert top.rerank_score is not None
    assert top.score == top.rerank_score
    assert reranked[1].rerank_rank == 2
    assert reranked[0].rerank_score >= reranked[1].rerank_score  # type: ignore[operator]

    # All original scores and metadata are preserved intact
    assert top.semantic_score == 0.70
    assert top.semantic_rank == 3
    assert top.bm25_score == 3.1
    assert top.bm25_rank == 1
    assert top.rrf_score == 0.035
    assert top.document_id == "doc_1"
    assert top.filename == "contract.pdf"
    assert top.page_number == 2
    assert top.page_locator == "Page 2"
    assert top.section_heading == "4. TERMINATION"
    assert top.raw_text.startswith("RAW::")
    assert top.is_untrusted_evidence is True


def test_empty_inputs_invalid_inputs_and_safe_prediction_errors() -> None:
    stub = _StubCrossEncoder()
    reranker = CrossEncoderReranker(model=stub, enabled=True)

    # Empty chunk list returns [] without invoking model
    assert reranker.rerank("termination", []) == []
    assert stub.batch_calls == []

    # Invalid constructor / query / top_n / chunk inputs
    with pytest.raises(InvalidRerankerInputError):
        CrossEncoderReranker(batch_size=0)
    with pytest.raises(InvalidRerankerInputError):
        CrossEncoderReranker(max_length=0)
    with pytest.raises(InvalidRerankerInputError):
        reranker.rerank("   ", [_make_chunk("c0", "Valid text")])
    with pytest.raises(InvalidRerankerInputError):
        reranker.rerank("termination", [_make_chunk("c0", "Valid text")], top_n=0)
    with pytest.raises(InvalidRerankerInputError):
        reranker.rerank("termination", [_make_chunk("c0", "   ")])
    with pytest.raises(InvalidRerankerInputError):
        reranker.rerank("termination", ["not a chunk"])  # type: ignore[list-item]

    # Score count mismatch rejected
    mismatch = CrossEncoderReranker(model=_StubCrossEncoder(wrong_count=True), enabled=True)
    with pytest.raises(InvalidRerankScoreError):
        mismatch.rerank("termination", [_make_chunk("c0", "A"), _make_chunk("c1", "B")])

    # Runtime exception inside model.predict never leaks internal path
    failing = CrossEncoderReranker(model=_StubCrossEncoder(raise_on_predict=True), enabled=True)
    with pytest.raises(RerankingError) as exc_info:
        failing.rerank("termination", [_make_chunk("c0", "Clause text")])
    assert r"C:\secret" not in str(exc_info.value)


def test_nan_and_inf_score_handling() -> None:
    chunks = [
        _make_chunk("c0", "First chunk"),
        _make_chunk("c1", "Second chunk"),
        _make_chunk("c2", "Third chunk"),
    ]

    # strict_scores=True rejects NaN/Inf explicitly
    for bad_val in (float("nan"), float("inf"), float("-inf")):
        strict_reranker = CrossEncoderReranker(
            model=_StubCrossEncoder(fixed_scores=[0.4, bad_val, 0.9]),
            strict_scores=True,
            enabled=True,
        )
        with pytest.raises(InvalidRerankScoreError):
            strict_reranker.rerank("query", chunks)

    # strict_scores=False safely demotes NaN/Inf chunks below finite scores
    lenient_reranker = CrossEncoderReranker(
        model=_StubCrossEncoder(fixed_scores=[0.4, float("nan"), 0.9]),
        strict_scores=False,
        enabled=True,
    )
    ordered = lenient_reranker.rerank("query", chunks)
    assert [c.chunk_id for c in ordered] == ["c2", "c0", "c1"]
    assert ordered[0].rerank_score == 0.9
    assert ordered[1].rerank_score == 0.4
    assert ordered[2].rerank_score is None
    assert ordered[2].rerank_rank is None


def test_reranking_enabled_disabled_and_cross_user_isolation() -> None:
    stub = _StubCrossEncoder(fixed_scores=[0.1, 0.9])
    disabled = CrossEncoderReranker(model=stub, enabled=False)
    chunks = [
        _make_chunk("c0", "Clause A", rrf_score=0.05),
        _make_chunk("c1", "Clause B", rrf_score=0.03),
    ]

    # Disabled reranker preserves input RRF order and does not invoke model
    res = disabled.rerank("query", chunks, top_n=1)
    assert len(res) == 1
    assert res[0].chunk_id == "c0"
    assert res[0].rerank_score is None
    assert stub.batch_calls == []

    # Cross-user chunk inside rerank() is blocked immediately
    enabled = CrossEncoderReranker(model=stub, enabled=True)
    mixed = [
        _make_chunk("c0", "Alice clause", user_id="user_alice"),
        _make_chunk("c1", "Bob confidential clause", user_id="user_bob"),
    ]
    with pytest.raises(RetrievalAuthorizationError):
        enabled.rerank("clause", mixed, authorized_user="user_alice")
    assert stub.batch_calls == []


def test_integration_with_hybrid_retriever_and_logging_safety(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    pdf_path = tmp_path / "agreement.pdf"
    pdf = pymupdf.open()
    p1 = pdf.new_page()
    p1.insert_text(
        (72, 72),
        "1. COMPENSATION\nSecret salary is $220,000 per year.\n\n"
        "2. CONFIDENTIALITY\nConfidential formulas must remain secret.",
        fontsize=11,
    )
    p2 = pdf.new_page()
    p2.insert_text(
        (72, 72),
        "3. TERMINATION\nEither party may terminate upon thirty (30) days prior written notice.",
        fontsize=11,
    )
    pdf.save(pdf_path)
    pdf.close()

    alice_chunks = chunk_document(
        preprocess_document(ingest_document(pdf_path)),
        document_id="doc_alice",
        chunk_size=300,
        chunk_overlap=30,
    )
    bob_chunks = chunk_document(
        preprocess_document(ingest_document(pdf_path)),
        document_id="doc_bob",
        chunk_size=300,
        chunk_overlap=30,
    )

    embedder = EmbeddingService(model=_SimpleConceptModel(), expected_dimension=4)
    store = QdrantVectorStore(
        mode="local",
        local_path=tmp_path / "qdrant_rerank",
        collection_name="phase8_col",
        vector_size=4,
    )
    bm25 = BM25Retriever()

    with store:
        store.upsert_chunks(alice_chunks, embedder.embed_chunks(alice_chunks), user_id="user_alice")
        store.upsert_chunks(bob_chunks, embedder.embed_chunks(bob_chunks), user_id="user_bob")
        bm25.index_chunks(alice_chunks, authorized_user="user_alice")
        bm25.index_chunks(bob_chunks, authorized_user="user_bob")

        semantic = SemanticRetriever(store, embedder)
        reranker = CrossEncoderReranker(model=_StubCrossEncoder(), enabled=True)
        hybrid = HybridRetriever(
            semantic,
            bm25,
            reranker=reranker,
            rerank_candidate_top_k=10,
        )

        with caplog.at_level(logging.DEBUG):
            secret_query = "How many days notice to terminate? SECRET_QUERY_TOKEN"
            results = hybrid.retrieve(
                secret_query,
                authorized_user=RetrievalAuthContext(user_id="user_alice", verified_by_server=True),
                top_k=2,
            )

        assert len(results) == 2
        assert all(r.user_id == "user_alice" for r in results)
        assert results[0].page_number == 2
        assert results[0].rerank_rank == 1
        assert results[0].rerank_score is not None
        assert results[0].rrf_score is not None
        assert results[0].semantic_score is not None

        # Per-call rerank=False disables reranking cleanly
        no_rerank_results = hybrid.retrieve(
            "How many days notice to terminate?",
            authorized_user="user_alice",
            top_k=2,
            rerank=False,
        )
        assert all(r.rerank_score is None for r in no_rerank_results)

        # Ensure neither query text nor confidential document text was logged
        log_blob = "\n".join(caplog.messages)
        assert "SECRET_QUERY_TOKEN" not in log_blob
        assert "$220,000" not in log_blob
        assert "Confidential formulas" not in log_blob


def test_optional_real_cross_encoder_model_if_cached() -> None:
    """Run real CrossEncoder scoring when ms-marco-MiniLM-L-6-v2 is cached locally."""
    clear_reranker_model_cache()
    try:
        model = get_cross_encoder(
            "cross-encoder/ms-marco-MiniLM-L-6-v2",
            local_files_only=True,
        )
    except RerankerModelLoadError:
        pytest.skip("cross-encoder/ms-marco-MiniLM-L-6-v2 not present in local HF cache")

    reranker = CrossEncoderReranker(model=model, enabled=True)
    chunks = [
        _make_chunk("c_irrel", "The office cafeteria serves lunch between noon and 2pm."),
        _make_chunk(
            "c_rel",
            "Either party may terminate this Employment Agreement upon thirty (30) days written notice.",
        ),
    ]
    ranked = reranker.rerank(
        "How much written notice is required to terminate the agreement?",
        chunks,
        top_n=2,
    )
    assert ranked[0].chunk_id == "c_rel"
    assert ranked[0].rerank_score > ranked[1].rerank_score  # type: ignore[operator]
