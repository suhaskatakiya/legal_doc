"""Tests for Phase 6 Qdrant vector store: persistence, filtering, isolation, and validation."""

from pathlib import Path

import pytest

from app.chunking import LegalChunker, chunk_document
from app.config import PROJECT_ROOT
from app.embeddings import EmbeddingService
from app.ingestion import ingest_document
from app.preprocessing import preprocess_document
from app.vectorstore import (
    CollectionNotFoundError,
    DuplicateDocumentError,
    QdrantVectorStore,
    VectorDimensionMismatchError,
    make_point_id,
)


def _sample_chunks(doc_id: str, text: str, filename: str = "contract.txt"):
    return LegalChunker(chunk_size=300, chunk_overlap=50).chunk_text(
        text, filename=filename, document_id=doc_id
    )


def test_stable_unique_point_ids() -> None:
    p1 = make_point_id("user_a", "doc_1", "doc_1_chunk_0000")
    p2 = make_point_id("user_a", "doc_1", "doc_1_chunk_0000")
    p3 = make_point_id("user_b", "doc_1", "doc_1_chunk_0000")
    p4 = make_point_id("user_a", "doc_2", "doc_2_chunk_0000")

    assert p1 == p2
    assert p1 != p3
    assert p1 != p4


def test_local_persistence_and_end_to_end_retrieval(tmp_path: Path) -> None:
    qdrant_dir = tmp_path / "qdrant_local"
    collection_name = "test_legal_docs"

    ingested = ingest_document(PROJECT_ROOT / "sample_documents" / "employment.pdf")
    preprocessed = preprocess_document(ingested)
    chunks = chunk_document(preprocessed, document_id="emp_pdf_1", chunk_size=500, chunk_overlap=80)

    embedder = EmbeddingService(expected_dimension=384)
    vectors = embedder.embed_chunks(chunks)

    # Store using local persistent Qdrant, then close
    with QdrantVectorStore(
        mode="local",
        local_path=qdrant_dir,
        collection_name=collection_name,
        vector_size=384,
    ) as store:
        res = store.upsert_chunks(chunks, vectors, user_id="user_alice")
        assert res.points_upserted == len(chunks)
        assert res.document_ids == ["emp_pdf_1"]

    # Reopen from disk to confirm local persistence
    with QdrantVectorStore(
        mode="local",
        local_path=qdrant_dir,
        collection_name=collection_name,
        vector_size=384,
    ) as reopened:
        assert reopened.collection_exists() is True
        assert reopened.get_document_chunk_count("emp_pdf_1", user_id="user_alice") == len(chunks)

        query_vec = embedder.embed_query("How many days notice are required for termination?")
        hits = reopened.search(query_vec, user_id="user_alice", top_k=3)

        assert len(hits) >= 1
        assert "termination" in hits[0].text.lower() or "thirty (30) days" in hits[0].text.lower()
        assert hits[0].filename == "employment.pdf"
        assert hits[0].page_number in (1, 2)
        assert hits[0].user_id == "user_alice"
        assert hits[0].raw_text


def test_user_isolation_and_document_filtering(tmp_path: Path) -> None:
    qdrant_dir = tmp_path / "qdrant_iso"
    embedder = EmbeddingService(expected_dimension=384)

    alice_chunks = _sample_chunks(
        "shared_doc_id",
        "1. COMPENSATION\nAlice earns $195,000 base salary with secret bonus terms.",
        filename="alice_offer.txt",
    )
    alice_doc2_chunks = _sample_chunks(
        "alice_nda",
        "1. CONFIDENTIALITY\nAlice NDA covers proprietary semiconductor designs for 5 years.",
        filename="alice_nda.txt",
    )
    bob_chunks = _sample_chunks(
        "shared_doc_id",
        "1. COMPENSATION\nBob earns $80,000 base salary under a separate contract.",
        filename="bob_offer.txt",
    )

    with QdrantVectorStore(
        mode="local",
        local_path=qdrant_dir,
        collection_name="iso_col",
        vector_size=384,
    ) as store:
        store.upsert_chunks(alice_chunks, embedder.embed_chunks(alice_chunks), user_id="user_alice")
        store.upsert_chunks(
            alice_doc2_chunks, embedder.embed_chunks(alice_doc2_chunks), user_id="user_alice"
        )
        store.upsert_chunks(bob_chunks, embedder.embed_chunks(bob_chunks), user_id="user_bob")

        q_vec = embedder.embed_query("base salary compensation")

        # Alice only retrieves Alice's data even though Bob shares the same document_id
        alice_hits = store.search(q_vec, user_id="user_alice", top_k=10)
        assert len(alice_hits) == 2
        assert all(h.user_id == "user_alice" for h in alice_hits)
        assert not any("Bob" in h.text for h in alice_hits)

        # Document filter scoped to Alice's 'alice_nda' only
        filtered_hits = store.search(
            q_vec, user_id="user_alice", document_ids=["alice_nda"], top_k=5
        )
        assert len(filtered_hits) == 1
        assert filtered_hits[0].document_id == "alice_nda"

        # Alice cannot delete Bob's document even with the same document_id
        deleted_for_alice = store.delete_document("shared_doc_id", user_id="user_alice")
        assert deleted_for_alice == len(alice_chunks)
        assert store.get_document_chunk_count("shared_doc_id", user_id="user_alice") == 0
        assert store.get_document_chunk_count("shared_doc_id", user_id="user_bob") == len(bob_chunks)


def test_duplicate_missing_collection_and_invalid_vector_errors(tmp_path: Path) -> None:
    qdrant_dir = tmp_path / "qdrant_err"
    chunks = _sample_chunks("doc_dup", "1. TERMINATION\nTermination requires 30 days notice.")
    valid_vecs = [[0.25, 0.25, 0.25, 0.25]]

    with QdrantVectorStore(
        mode="local",
        local_path=qdrant_dir,
        collection_name="err_col",
        vector_size=4,
    ) as store:
        # Searching or deleting before collection exists raises CollectionNotFoundError
        with pytest.raises(CollectionNotFoundError):
            store.search([0.1, 0.2, 0.3, 0.4], user_id="user_1")
        with pytest.raises(CollectionNotFoundError):
            store.delete_document("doc_dup", user_id="user_1")

        # Invalid dimension rejected before insertion
        with pytest.raises(VectorDimensionMismatchError):
            store.upsert_chunks(chunks, [[0.1, 0.2]], user_id="user_1")

        # NaN vector rejected
        with pytest.raises(VectorDimensionMismatchError):
            store.upsert_chunks(chunks, [[float("nan"), 0.1, 0.2, 0.3]], user_id="user_1")

        # Valid insert succeeds
        store.upsert_chunks(chunks, valid_vecs, user_id="user_1")

        # Duplicate document raises DuplicateDocumentError unless replace_existing=True
        with pytest.raises(DuplicateDocumentError):
            store.upsert_chunks(chunks, valid_vecs, user_id="user_1")

        replaced = store.upsert_chunks(chunks, valid_vecs, user_id="user_1", replace_existing=True)
        assert replaced.replaced_existing is True
        assert store.get_document_chunk_count("doc_dup", user_id="user_1") == 1

        # Query vector with wrong dimension rejected
        with pytest.raises(VectorDimensionMismatchError):
            store.search([0.1, 0.2], user_id="user_1")

        # Mismatched chunk vs embedding list length rejected
        with pytest.raises(ValueError):
            store.upsert_chunks(chunks, [], user_id="user_1")
