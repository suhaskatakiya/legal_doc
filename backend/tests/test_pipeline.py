"""End-to-end Phase 10 RAG pipeline tests (mocked embeddings/reranker/Gemini, real local Qdrant)."""

import json
import math
from pathlib import Path
from typing import Any

import docx
import pymupdf
import pytest

from app.chunking import LegalChunker
from app.embeddings import EmbeddingService
from app.generation import BaseLLMClient, LLMGenerationResult
from app.ingestion import CorruptedDocumentError, EmptyDocumentError, UnsupportedFileTypeError
from app.pipeline import DocumentNotFoundPipelineError, LocalDocumentStore, RAGPipeline
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever, RetrievalAuthContext
from app.vectorstore import DuplicateDocumentError, QdrantVectorStore


class _DeterministicConceptEmbedder:
    """Fast deterministic 6-D embedder for end-to-end tests without HF downloads."""

    _AXES = (
        ("terminat", "notice", "thirty"),
        ("salary", "pay", "compensation", "invoice", "fee"),
        ("confident", "nda", "secret", "proprietary"),
        ("indemnif", "liabil", "damage", "50,000"),
        ("govern", "law", "california", "york"),
        ("non-compete", "compete", "restrict"),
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
            low = text.lower()
            vec = [0.1 + sum(1.0 for kw in grp if kw in low) for grp in self._AXES]
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class _DeterministicCrossEncoder:
    def predict(
        self,
        sentences: list[tuple[str, str]],
        *,
        batch_size: int = 16,
        show_progress_bar: bool = False,
    ) -> list[float]:
        scores: list[float] = []
        for query, doc_text in sentences:
            q_tokens = set(query.lower().split())
            d_lower = doc_text.lower()
            scores.append(sum(1.0 for tok in q_tokens if tok in d_lower))
        return scores


class _GroundedMockLLM:
    """Mock BaseLLMClient returning valid grounded JSON citing S1."""

    provider_name = "mock_gemini"
    model_name = "gemini-3.5-flash-lite"
    temperature = 0.1
    max_output_tokens = 1500

    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate(
        self,
        system_instruction: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
        response_mime_type: str | None = None,
    ) -> LLMGenerationResult:
        self.calls.append(user_prompt)
        payload = {
            "answer": "Based on the retrieved excerpt [S1], termination requires 30 days prior written notice.",
            "cited_source_ids": ["S1"],
            "claims": [
                {
                    "statement": "Termination requires 30 days prior written notice.",
                    "source_ids": ["S1"],
                }
            ],
            "insufficient_evidence": False,
            "conflicting_evidence": False,
        }
        return LLMGenerationResult(
            raw_text=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
            finish_reason="STOP",
            prompt_tokens=90,
            output_tokens=30,
            latency_ms=15.0,
        )


def _create_sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "1. COMPENSATION\nAnnual salary is $145,000 paid bi-weekly.", fontsize=11)
    p2 = doc.new_page()
    p2.insert_text((72, 72), "2. TERMINATION\nEither party may terminate upon 30 days prior written notice.", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _create_sample_docx_bytes(tmp_path: Path) -> bytes:
    path = tmp_path / "temp_nda.docx"
    d = docx.Document()
    d.add_heading("1. CONFIDENTIALITY", level=1)
    d.add_paragraph("Recipient shall protect all Confidential Information for five (5) years.")
    d.save(path)
    return path.read_bytes()


def _make_pipeline(tmp_path: Path, *, llm: BaseLLMClient | None = None) -> RAGPipeline:
    doc_store = LocalDocumentStore(
        upload_dir=tmp_path / "uploads",
        registry_path=tmp_path / "registry.json",
    )
    embedder = EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6)
    vector_store = QdrantVectorStore(
        mode="local",
        local_path=tmp_path / "qdrant",
        collection_name="phase10_test_col",
        vector_size=6,
    )
    reranker = CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True)
    return RAGPipeline(
        document_store=doc_store,
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=embedder,
        vector_store=vector_store,
        bm25_retriever=BM25Retriever(),
        reranker=reranker,
        llm_client=llm or _GroundedMockLLM(),
    )


def test_end_to_end_pdf_docx_txt_and_restart_bm25_sync(tmp_path: Path) -> None:
    pdf_bytes = _create_sample_pdf_bytes()
    docx_bytes = _create_sample_docx_bytes(tmp_path)
    txt_bytes = b"1. LIABILITY\nTotal liability shall not exceed $50,000."

    pipeline = _make_pipeline(tmp_path)
    alice = RetrievalAuthContext(user_id="user_alice", verified_by_server=True)

    try:
        r_pdf = pipeline.ingest_upload("employment.pdf", pdf_bytes, authorized_user=alice)
        r_docx = pipeline.ingest_upload("nda.docx", docx_bytes, authorized_user=alice)
        r_txt = pipeline.ingest_upload("msa.txt", txt_bytes, authorized_user=alice)

        assert r_pdf.document.status == "indexed"
        assert r_pdf.document.total_pages == 2
        assert r_docx.document.has_reliable_pagination is False
        assert r_txt.document.file_type == "txt"

        # End-to-end ask against PDF
        answer_pdf = pipeline.ask(
            "How many days notice are required for termination?",
            authorized_user=alice,
            document_ids=[r_pdf.document.document_id],
        )
        assert answer_pdf.insufficient_evidence is False
        assert len(answer_pdf.citations) == 1
        assert answer_pdf.citations[0].filename == "employment.pdf"
        assert answer_pdf.citations[0].page_number == 2
        assert "30 days" in answer_pdf.answer

        # Unpaginated DOCX preserves page_number=None and Paragraph locator
        answer_docx = pipeline.ask(
            "How long must Confidential Information be protected?",
            authorized_user=alice,
            document_ids=[r_docx.document.document_id],
        )
        assert answer_docx.citations[0].filename == "nda.docx"
        assert answer_docx.citations[0].page_number is None
        assert "Paragraph" in answer_docx.citations[0].page_locator
    finally:
        pipeline.close()

    # Simulate application restart: new RAGPipeline with empty in-memory BM25 syncs from local Qdrant
    restarted = _make_pipeline(tmp_path)
    try:
        assert restarted.bm25_retriever.count_user_chunks(authorized_user=alice) == 0
        answer_after_restart = restarted.ask(
            "termination 30 days notice",
            authorized_user=alice,
        )
        assert restarted.bm25_retriever.count_user_chunks(authorized_user=alice) >= 3
        assert len(answer_after_restart.citations) >= 1
    finally:
        restarted.close()


def test_duplicate_uploads_deletion_and_user_isolation(tmp_path: Path) -> None:
    pdf_bytes = _create_sample_pdf_bytes()
    pipeline = _make_pipeline(tmp_path)
    alice = RetrievalAuthContext(user_id="user_alice", verified_by_server=True)
    bob = RetrievalAuthContext(user_id="user_bob", verified_by_server=True)

    try:
        res1 = pipeline.ingest_upload("employment.pdf", pdf_bytes, authorized_user=alice)
        doc_id = res1.document.document_id

        # Duplicate upload raises DuplicateDocumentError unless replace_existing=True
        with pytest.raises(DuplicateDocumentError):
            pipeline.ingest_upload("employment.pdf", pdf_bytes, authorized_user=alice)

        replaced = pipeline.ingest_upload(
            "employment.pdf", pdf_bytes, authorized_user=alice, replace_existing=True
        )
        assert replaced.replaced_existing is True
        assert len(pipeline.list_documents(authorized_user=alice)) == 1

        # Bob cannot see, get, retrieve, or delete Alice's document (even knowing doc_id)
        assert pipeline.list_documents(authorized_user=bob) == []
        with pytest.raises(DocumentNotFoundPipelineError):
            pipeline.get_document(doc_id, authorized_user=bob)
        with pytest.raises(DocumentNotFoundPipelineError):
            pipeline.delete_document(doc_id, authorized_user=bob)

        bob_answer = pipeline.ask(
            "What is the termination notice?",
            authorized_user=bob,
            document_ids=[doc_id],
        )
        assert bob_answer.insufficient_evidence is True
        assert bob_answer.citations == []

        # Bob uploads the exact same file -> isolated under Bob's namespace
        pipeline.ingest_upload("bob_copy.pdf", pdf_bytes, authorized_user=bob)

        # Alice deletes her document -> Alice loses access while Bob's stays intact
        deleted_count = pipeline.delete_document(doc_id, authorized_user=alice)
        assert deleted_count == res1.chunks_indexed
        assert pipeline.list_documents(authorized_user=alice) == []
        assert pipeline.bm25_retriever.count_user_chunks(authorized_user=alice) == 0
        assert len(pipeline.list_documents(authorized_user=bob)) == 1

        after_delete = pipeline.ask("What is the termination notice?", authorized_user=alice)
        assert after_delete.insufficient_evidence is True
    finally:
        pipeline.close()


def test_failed_ingestion_leaves_no_misleading_records(tmp_path: Path) -> None:
    pipeline = _make_pipeline(tmp_path)
    alice = RetrievalAuthContext(user_id="user_alice", verified_by_server=True)

    try:
        # Unsupported extension
        with pytest.raises(UnsupportedFileTypeError):
            pipeline.ingest_upload("malware.exe", b"MZ...", authorized_user=alice)

        # Corrupted PDF
        with pytest.raises(CorruptedDocumentError):
            pipeline.ingest_upload("broken.pdf", b"not a pdf", authorized_user=alice)

        # Scanned image-only PDF with 0 extractable text
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 80), False)
        pix.clear_with(240)
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_image(pymupdf.Rect(20, 20, 100, 100), pixmap=pix)
        scanned_bytes = doc.tobytes()
        doc.close()

        with pytest.raises(EmptyDocumentError):
            pipeline.ingest_upload("scanned.pdf", scanned_bytes, authorized_user=alice)

        assert pipeline.list_documents(authorized_user=alice) == []
    finally:
        pipeline.close()
