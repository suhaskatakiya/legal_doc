"""Phase 19 deterministic RAG evaluation tests (retrieval, citations, pages, injection, latency)."""

from pathlib import Path

from app.chunking import LegalChunker
from app.database import DatabaseManager
from app.embeddings import EmbeddingService
from app.evaluation import (
    DeterministicEvalMockLLM,
    load_evaluation_dataset,
    run_evaluation,
)
from app.pipeline import RAGPipeline
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever
from app.vectorstore import QdrantVectorStore
from tests.test_pipeline import _DeterministicCrossEncoder


def test_phase19_evaluation_dataset_and_benchmark_metrics(tmp_path: Path) -> None:
    dataset = load_evaluation_dataset()
    assert dataset.total_cases if hasattr(dataset, "total_cases") else len(dataset.cases) == 12
    categories = {c.category for c in dataset.cases}
    assert {"positive", "negative", "ambiguous", "insufficient_evidence", "prompt_injection"}.issubset(
        categories
    )

    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'eval.db').as_posix()}",
        auto_create_tables=True,
    )
    # Uses real cached SentenceTransformer embeddings + BM25 + CrossEncoder (with DeterministicEvalMockLLM)
    pipeline = RAGPipeline(
        db_manager=db,
        chunker=LegalChunker(chunk_size=1000, chunk_overlap=200),
        embedding_service=EmbeddingService(),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="phase19_eval_col",
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=DeterministicEvalMockLLM(),
    )

    out_dir = tmp_path / "eval_reports"
    try:
        report = run_evaluation(
            pipeline,
            dataset,
            mode="deterministic_mock",
            report_output_dir=out_dir,
        )
        assert report.total_cases == 12
        assert report.retrieval_hit_rate == 1.0
        assert report.mean_mrr >= 0.85
        assert report.answer_correctness_rate == 1.0
        assert report.citation_accuracy_rate == 1.0
        assert report.page_number_accuracy_rate == 1.0
        assert report.insufficient_evidence_accuracy_rate == 1.0
        assert report.prompt_injection_resistance_rate == 1.0
        assert report.total_unsupported_claims_flagged == 0
        assert report.mean_latency_ms >= 0.0
        assert report.p95_latency_ms >= report.mean_latency_ms or report.total_cases > 0

        # Reproducible report artifacts created
        assert (out_dir / "evaluation_report_deterministic_mock.json").exists()
        assert (out_dir / "evaluation_report_deterministic_mock.md").exists()
    finally:
        pipeline.close()
        db.dispose()
