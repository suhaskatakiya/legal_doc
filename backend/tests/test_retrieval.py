"""Comprehensive Phase 7 tests for Semantic, BM25, Hybrid RRF retrieval, filtering, and isolation."""

import math
from pathlib import Path
from typing import Any

import docx
import pymupdf
import pytest
from pydantic import ValidationError

from app.chunking import LegalChunker, chunk_document
from app.embeddings import EmbeddingError, EmbeddingService
from app.ingestion import ingest_document
from app.preprocessing import preprocess_document
from app.retrieval import (
    BM25Retriever,
    EmptyQueryError,
    HybridRetriever,
    InvalidRetrievalConfigError,
    RetrievalAuthContext,
    RetrievalAuthorizationError,
    RetrievalError,
    RetrievalFilters,
    SemanticRetriever,
    reciprocal_rank_fusion,
)
from app.vectorstore import QdrantVectorStore


class _DeterministicLegalModel:
    """Fast deterministic 8-D concept embedder for unit tests without model downloads."""

    _AXES = (
        ("terminat", "notice", "cause", "end"),
        ("salary", "pay", "payment", "invoice", "fee", "compensation"),
        ("confident", "nda", "secret", "disclos", "proprietary"),
        ("indemnif", "liabil", "damage", "breach", "loss"),
        ("govern", "law", "jurisdiction", "california", "york", "dispute"),
        ("intellectu", "invention", "patent", "copyright", "ownership"),
        ("non-compete", "compete", "solicit", "restriction"),
        ("force", "majeure", "act", "delay"),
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
        vectors: list[list[float]] = []
        for text in items:
            lower = text.lower()
            vec = [0.05] * len(self._AXES)
            for idx, keywords in enumerate(self._AXES):
                score = sum(1.0 for kw in keywords if kw in lower)
                vec[idx] += score
            if normalize_embeddings:
                norm = math.sqrt(sum(v * v for v in vec)) or 1.0
                vec = [v / norm for v in vec]
            vectors.append(vec)
        return vectors


def _build_fixture_corpus(tmp_path: Path):
    """Create multi-format legal corpus (PDF, unpaginated DOCX, TXT) and return chunks + stores."""
    # 1. Multi-page PDF
    pdf_path = tmp_path / "employment_contract.pdf"
    pdf = pymupdf.open()
    p1 = pdf.new_page()
    p1.insert_text(
        (72, 72),
        "1. COMPENSATION\nCompany shall pay Employee an annual salary of $150,000 payable monthly.",
        fontsize=11,
    )
    p2 = pdf.new_page()
    p2.insert_text(
        (72, 72),
        "2. TERMINATION\nEither party may terminate upon thirty (30) days prior written notice.",
        fontsize=11,
    )
    pdf.save(pdf_path)
    pdf.close()

    # 2. Unpaginated DOCX (no explicit page breaks)
    docx_path = tmp_path / "confidentiality_nda.docx"
    d = docx.Document()
    d.add_heading("1. CONFIDENTIALITY", level=1)
    d.add_paragraph(
        "Recipient shall protect all Confidential Information and proprietary source code for 5 years."
    )
    d.add_heading("2. GOVERNING LAW", level=1)
    d.add_paragraph("This NDA is governed by the laws of the State of New York.")
    d.save(docx_path)

    # 3. Plain TXT
    txt_path = tmp_path / "msa_terms.txt"
    txt_path.write_text(
        "3.1 LIMITATION OF LIABILITY\n"
        "Provider indemnification and liability under Section 4.2 shall not exceed $50,000.\n\n"
        "3.2 NON-COMPETE\n"
        "Contractor agrees to a non-compete restriction for twelve (12) months.",
        encoding="utf-8",
    )

    chunker = LegalChunker(chunk_size=350, chunk_overlap=40)
    pdf_chunks = chunk_document(preprocess_document(ingest_document(pdf_path)), document_id="doc_pdf", chunk_size=350, chunk_overlap=40)
    docx_chunks = chunk_document(preprocess_document(ingest_document(docx_path)), document_id="doc_docx", chunk_size=350, chunk_overlap=40)
    txt_chunks = chunk_document(preprocess_document(ingest_document(txt_path)), document_id="doc_txt", chunk_size=350, chunk_overlap=40)
    all_chunks = [*pdf_chunks, *docx_chunks, *txt_chunks]

    embedder = EmbeddingService(model=_DeterministicLegalModel(), expected_dimension=8)
    store = QdrantVectorStore(
        mode="local",
        local_path=tmp_path / "qdrant_db",
        collection_name="phase7_test",
        vector_size=8,
    )
    vectors = embedder.embed_chunks(all_chunks)
    store.upsert_chunks(all_chunks, vectors, user_id="user_alice")

    bm25 = BM25Retriever()
    bm25.index_chunks(all_chunks, authorized_user="user_alice")

    semantic = SemanticRetriever(store, embedder)
    hybrid = HybridRetriever(semantic, bm25, rrf_k=60, semantic_top_k=10, bm25_top_k=10)
    return store, embedder, semantic, bm25, hybrid, all_chunks, chunker


def test_semantic_search_relevance_and_metadata(tmp_path: Path) -> None:
    store, _, semantic, _, _, _, _ = _build_fixture_corpus(tmp_path)
    with store:
        hits = semantic.retrieve(
            "How many days notice are required to terminate?",
            authorized_user=RetrievalAuthContext(user_id="user_alice", verified_by_server=True),
            top_k=2,
        )
        assert len(hits) == 2
        assert hits[0].document_id == "doc_pdf"
        assert hits[0].page_number == 2
        assert hits[0].page_locator == "Page 2"
        assert hits[0].retrieval_method == "semantic"
        assert hits[0].semantic_rank == 1
        assert hits[0].is_untrusted_evidence is True
        assert "thirty (30) days" in hits[0].text


def test_bm25_keyword_relevance_and_sync_from_qdrant(tmp_path: Path) -> None:
    store, _, _, bm25, _, _, _ = _build_fixture_corpus(tmp_path)
    with store:
        # Exact section number & hyphenated keyword retrieval
        hits = bm25.retrieve(
            "Section 4.2 indemnification non-compete",
            authorized_user="user_alice",
            top_k=3,
        )
        assert len(hits) >= 1
        assert hits[0].document_id == "doc_txt"
        assert hits[0].retrieval_method == "bm25"
        assert hits[0].bm25_rank == 1
        assert hits[0].bm25_score is not None and hits[0].bm25_score > 0

        # Sync a fresh BM25Retriever directly from Qdrant
        synced_bm25 = BM25Retriever()
        count = synced_bm25.sync_from_vectorstore(store, authorized_user="user_alice")
        assert count == bm25.count_user_chunks(authorized_user="user_alice")
        synced_hits = synced_bm25.retrieve("non-compete", authorized_user="user_alice", top_k=2)
        assert len(synced_hits) >= 1
        assert "non-compete" in synced_hits[0].text.lower()


def test_hybrid_retrieval_rrf_ranking_and_deduplication(tmp_path: Path) -> None:
    store, _, _, bm25, hybrid, _, _ = _build_fixture_corpus(tmp_path)
    with store:
        hits = hybrid.retrieve(
            "termination thirty days written notice",
            authorized_user="user_alice",
            top_k=5,
        )
        assert len(hits) >= 1
        # No duplicate (document_id, chunk_id) pairs
        keys = [(h.document_id, h.chunk_id) for h in hits]
        assert len(keys) == len(set(keys))

        top = hits[0]
        assert top.retrieval_method == "hybrid"
        assert top.document_id == "doc_pdf"
        assert top.semantic_rank is not None
        assert top.bm25_rank is not None
        assert top.rrf_score is not None
        expected_rrf = (1.0 / (60 + top.semantic_rank)) + (1.0 / (60 + top.bm25_rank))
        assert math.isclose(top.rrf_score, expected_rrf, rel_tol=1e-9)

        # Handles one retriever returning empty results gracefully
        bm25.clear_user_index(authorized_user="user_alice")
        semantic_only_hybrid = hybrid.retrieve(
            "annual salary compensation",
            authorized_user="user_alice",
            top_k=3,
        )
        assert len(semantic_only_hybrid) >= 1
        assert semantic_only_hybrid[0].bm25_rank is None
        assert semantic_only_hybrid[0].semantic_rank == 1


def test_reciprocal_rank_fusion_weights_and_config() -> None:
    from app.retrieval import RetrievedChunk

    def _chunk(cid: str, score: float, method: str) -> RetrievedChunk:
        return RetrievedChunk(
            point_id=cid,
            chunk_id=cid,
            document_id="d1",
            user_id="u1",
            text=f"Text for {cid}",
            filename="f.pdf",
            file_type="pdf",
            page_locator="Page 1",
            retrieval_method=method,  # type: ignore[arg-type]
            score=score,
        )

    sem = [_chunk("c_sem_top", 0.95, "semantic"), _chunk("c_both", 0.80, "semantic")]
    bm = [_chunk("c_bm_top", 5.0, "bm25"), _chunk("c_both", 4.0, "bm25")]

    # c_both appears in both lists (rank 2 in each) so it beats single-list rank-1 items under equal weights
    fused = reciprocal_rank_fusion(sem, bm, rrf_k=60, semantic_weight=1.0, bm25_weight=1.0)
    assert [c.chunk_id for c in fused] == ["c_both", "c_sem_top", "c_bm_top"]

    # Heavy semantic weight lets c_sem_top (5/(1+1)=2.5) beat c_both (5/(1+2) + 1/(1+2)=2.0)
    sem_heavy = reciprocal_rank_fusion(sem, bm, rrf_k=1, semantic_weight=5.0, bm25_weight=1.0)
    assert sem_heavy[0].chunk_id == "c_sem_top"

    with pytest.raises(InvalidRetrievalConfigError):
        reciprocal_rank_fusion(sem, bm, rrf_k=0)
    with pytest.raises(InvalidRetrievalConfigError):
        reciprocal_rank_fusion(sem, bm, semantic_weight=0.0, bm25_weight=0.0)


def test_metadata_filtering_and_unpaginated_docx_behavior(tmp_path: Path) -> None:
    store, _, semantic, bm25, hybrid, _, _ = _build_fixture_corpus(tmp_path)
    with store:
        # Filter by file_type=docx -> unpaginated DOCX has page_number=None and Paragraph locator
        docx_hits = hybrid.retrieve(
            "confidential proprietary",
            authorized_user="user_alice",
            filters=RetrievalFilters(file_types=["docx"]),
            top_k=5,
        )
        assert len(docx_hits) >= 1
        assert all(h.file_type == "docx" for h in docx_hits)
        assert all(h.page_number is None for h in docx_hits)
        assert all("Paragraph" in h.page_locator for h in docx_hits)

        # Filter by page_numbers=[2] -> matches ONLY Page 2 of PDF, NEVER unpaginated DOCX
        page2_hits = hybrid.retrieve(
            "confidentiality salary termination New York",
            authorized_user="user_alice",
            filters=RetrievalFilters(page_numbers=[2]),
            top_k=5,
        )
        assert len(page2_hits) == 1
        assert page2_hits[0].document_id == "doc_pdf"
        assert page2_hits[0].page_number == 2

        # Filter by filename
        txt_hits = semantic.retrieve(
            "indemnification",
            authorized_user="user_alice",
            filters=RetrievalFilters(filenames=["msa_terms.txt"]),
            top_k=5,
        )
        assert len(txt_hits) >= 1
        assert all(h.filename == "msa_terms.txt" for h in txt_hits)

        # Filter by section_heading
        heading_hits = bm25.retrieve(
            "State of New York",
            authorized_user="user_alice",
            filters=RetrievalFilters(section_headings=["GOVERNING LAW"]),
            top_k=5,
        )
        assert len(heading_hits) == 1
        assert heading_hits[0].section_heading == "2. GOVERNING LAW"

        # Filter by missing document_id -> returns empty cleanly
        missing_hits = hybrid.retrieve(
            "salary",
            authorized_user="user_alice",
            filters=RetrievalFilters(document_ids=["nonexistent_doc_999"]),
            top_k=5,
        )
        assert missing_hits == []


def test_cross_user_isolation_and_authorization_guards(tmp_path: Path) -> None:
    store, embedder, semantic, bm25, hybrid, _, chunker = _build_fixture_corpus(tmp_path)
    with store:
        bob_chunks = chunker.chunk_text(
            "1. CONFIDENTIALITY\nBob has secret merger agreement terms worth $99,000,000.",
            filename="bob_merger.txt",
            document_id="doc_pdf",  # Same document_id as Alice's PDF!
        )
        store.upsert_chunks(bob_chunks, embedder.embed_chunks(bob_chunks), user_id="user_bob")
        bm25.index_chunks(bob_chunks, authorized_user="user_bob")

        # Client cannot spoof user_id inside RetrievalFilters
        with pytest.raises(ValidationError):
            RetrievalFilters(user_id="user_bob")  # type: ignore[call-arg]

        # Unverified auth context is rejected
        unverified = RetrievalAuthContext(user_id="user_bob", verified_by_server=False)
        with pytest.raises(RetrievalAuthorizationError):
            hybrid.retrieve("merger agreement", authorized_user=unverified)

        # Alice cannot retrieve Bob's chunks even when filtering by shared document_id
        alice_hits = hybrid.retrieve(
            "secret merger agreement $99,000,000",
            authorized_user="user_alice",
            filters=RetrievalFilters(document_ids=["doc_pdf"]),
            top_k=10,
        )
        assert all(h.user_id == "user_alice" for h in alice_hits)
        assert not any("Bob" in h.text or "99,000,000" in h.text for h in alice_hits)

        # User Charlie with no documents gets empty list
        assert semantic.retrieve("salary", authorized_user="user_charlie") == []
        assert bm25.retrieve("salary", authorized_user="user_charlie") == []
        assert hybrid.retrieve("salary", authorized_user="user_charlie") == []


def test_empty_queries_empty_indexes_and_retrieval_errors(tmp_path: Path) -> None:
    embedder = EmbeddingService(model=_DeterministicLegalModel(), expected_dimension=8)
    empty_store = QdrantVectorStore(
        mode="local",
        local_path=tmp_path / "empty_qdrant",
        collection_name="empty_col",
        vector_size=8,
    )
    empty_bm25 = BM25Retriever()
    semantic = SemanticRetriever(empty_store, embedder)
    hybrid = HybridRetriever(semantic, empty_bm25)

    with empty_store:
        # Empty indexes return []
        assert semantic.retrieve("termination", authorized_user="user_a") == []
        assert empty_bm25.retrieve("termination", authorized_user="user_a") == []
        assert hybrid.retrieve("termination", authorized_user="user_a") == []

        # Empty / whitespace queries raise EmptyQueryError
        for retriever in (semantic, empty_bm25, hybrid):
            with pytest.raises(EmptyQueryError):
                retriever.retrieve("   ", authorized_user="user_a")

        # Punctuation-only query in BM25 returns [] safely
        assert empty_bm25.retrieve("???", authorized_user="user_a") == []

        # Invalid top_k raises ValueError
        with pytest.raises(ValueError):
            hybrid.retrieve("termination", authorized_user="user_a", top_k=0)

    # Underlying embedding failure is wrapped in RetrievalError cleanly
    class _FailingEmbedder(EmbeddingService):
        def embed_query(self, query: str) -> list[float]:
            raise EmbeddingError("Simulated embedder crash")

    broken_store = QdrantVectorStore(
        mode="local",
        local_path=tmp_path / "broken_qdrant",
        collection_name="broken_col",
        vector_size=8,
    )
    with broken_store:
        broken_store.ensure_collection(8)
        broken_sem = SemanticRetriever(broken_store, _FailingEmbedder(model=_DeterministicLegalModel(), expected_dimension=8))
        with pytest.raises(RetrievalError):
            broken_sem.retrieve("termination", authorized_user="user_a")
