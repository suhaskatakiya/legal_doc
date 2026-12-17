"""Optional manual end-to-end smoke test (Ingestion -> Embeddings -> Qdrant -> Hybrid+Rerank -> Gemini)."""

import tempfile
from pathlib import Path

from app.config import PROJECT_ROOT, settings
from app.embeddings import EmbeddingService
from app.pipeline import LocalDocumentStore, RAGPipeline
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever, RetrievalAuthContext
from app.vectorstore import QdrantVectorStore


def main() -> None:
    if not settings.GEMINI_API_KEY:
        print("GEMINI_API_KEY is not configured in backend/.env.")
        return

    sample_pdf = PROJECT_ROOT / "sample_documents" / "employment.pdf"
    if not sample_pdf.exists():
        print(f"Missing sample document: {sample_pdf}")
        return

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        pipeline = RAGPipeline(
            document_store=LocalDocumentStore(
                upload_dir=tmp_dir / "uploads",
                registry_path=tmp_dir / "registry.json",
            ),
            embedding_service=EmbeddingService(),
            vector_store=QdrantVectorStore(
                mode="local",
                local_path=tmp_dir / "qdrant",
                collection_name="smoke_e2e",
                vector_size=settings.EMBEDDING_DIMENSION or 384,
            ),
            bm25_retriever=BM25Retriever(),
            reranker=CrossEncoderReranker(enabled=settings.RERANKER_ENABLED),
        )
        try:
            auth = RetrievalAuthContext(user_id="smoke_user", verified_by_server=True)
            ingest_res = pipeline.ingest_file(sample_pdf, authorized_user=auth)
            print(
                f"Indexed: id={ingest_res.document.document_id}, "
                f"chunks={ingest_res.chunks_indexed}, pages={ingest_res.document.total_pages}"
            )

            answer = pipeline.ask(
                "How much written notice is required to terminate this agreement?",
                authorized_user=auth,
                document_ids=[ingest_res.document.document_id],
            )
            print("Model:", answer.model_info.model_name)
            print("Answer:", answer.answer)
            print("Citations:", [c.model_dump() for c in answer.citations])
            print("Insufficient Evidence:", answer.insufficient_evidence)
            print("Warnings:", answer.warnings)
        finally:
            pipeline.close()


if __name__ == "__main__":
    main()
