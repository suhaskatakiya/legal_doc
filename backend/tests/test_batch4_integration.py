"""Batch 4 end-to-end integration tests: SQLAlchemy persistence + real JWT multi-user isolation."""

from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.chunking import LegalChunker
from app.config import settings
from app.database import DatabaseManager, SQLAnalysisStore
from app.embeddings import EmbeddingService
from app.main import create_app
from app.pipeline import RAGPipeline
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever
from app.vectorstore import QdrantVectorStore
from tests.test_batch3_integration import _Batch3RouterMockLLM
from tests.test_pipeline import (
    _DeterministicConceptEmbedder,
    _DeterministicCrossEncoder,
    _create_sample_pdf_bytes,
)

BATCH4_JWT_SECRET = "batch4-integration-strong-jwt-secret-key-64chars"


def test_batch4_real_sql_and_jwt_two_user_isolation_across_all_features(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "APP_ENV", "test")
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ALLOW_LOCAL_DEV_AUTH_FALLBACK", False)
    monkeypatch.setattr(settings, "PERSISTENCE_BACKEND", "sql")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", BATCH4_JWT_SECRET)
    monkeypatch.setattr(settings, "BCRYPT_ROUNDS", 4)
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "REPORTS_DIR", tmp_path / "reports")

    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'batch4.db').as_posix()}",
        auto_create_tables=True,
    )
    mock_llm = _Batch3RouterMockLLM()
    pipeline = RAGPipeline(
        db_manager=db,
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="batch4_sql_col",
            vector_size=6,
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=mock_llm,
    )
    app = create_app(pipeline=pipeline)

    pdf_bytes_a = _create_sample_pdf_bytes()
    contract_b_txt = (
        "1. COMPENSATION\nAnnual salary is $160,000 paid bi-weekly.\n\n"
        "2. CONFIDENTIALITY\nEmployee shall protect proprietary company data.\n"
    ).encode("utf-8")

    try:
        with TestClient(app) as client:
            # 1. Register Alice & Bob with real JWTs (no dependency_overrides!)
            reg_a = client.post(
                "/api/v1/auth/register",
                json={"email": "alice@lawfirm.com", "password": "AlicePassword1"},
            )
            assert reg_a.status_code == 201
            alice_headers = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

            reg_b = client.post(
                "/api/v1/auth/register",
                json={"email": "bob@otherfirm.com", "password": "BobPassword1"},
            )
            assert reg_b.status_code == 201
            bob_headers = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

            # 2. Alice uploads Contract A & Contract B -> job tracking recorded in SQL
            up_a = client.post(
                "/api/v1/documents/upload",
                headers=alice_headers,
                files={"file": ("employment_v1.pdf", pdf_bytes_a, "application/pdf")},
            )
            assert up_a.status_code == 201
            doc_a = up_a.json()["document"]["document_id"]
            job_a = up_a.json()["job_id"]
            assert job_a is not None

            job_resp = client.get(f"/api/v1/documents/jobs/{job_a}", headers=alice_headers)
            assert job_resp.status_code == 200
            assert job_resp.json()["status"] == "completed"
            assert job_resp.json()["progress_percent"] == 100
            assert job_resp.json()["document_id"] == doc_a

            up_b = client.post(
                "/api/v1/documents/upload",
                headers=alice_headers,
                files={"file": ("employment_v2.txt", contract_b_txt, "text/plain")},
            )
            assert up_b.status_code == 201
            doc_b = up_b.json()["document"]["document_id"]

            # 3. Alice chats inside SQL-persisted conversation
            conv_resp = client.post(
                "/api/v1/chat/conversations",
                headers=alice_headers,
                json={"document_ids": [doc_a]},
            )
            assert conv_resp.status_code == 201
            conv_id = conv_resp.json()["conversation_id"]

            ask_resp = client.post(
                "/api/v1/chat/ask",
                headers=alice_headers,
                json={"question": "What is the termination notice?", "conversation_id": conv_id},
            )
            assert ask_resp.status_code == 200
            assert "30 days" in ask_resp.json()["answer"]

            # 4. Alice runs analysis + force_refresh (verifies historical analysis version preservation)
            run1 = client.post(f"/api/v1/analysis/{doc_a}/run", headers=alice_headers)
            assert run1.status_code == 200
            run2 = client.post(
                f"/api/v1/analysis/{doc_a}/run?force_refresh=true", headers=alice_headers
            )
            assert run2.status_code == 200
            assert isinstance(pipeline.analysis_store, SQLAnalysisStore)
            history = pipeline.analysis_store.list_bundle_history(
                doc_a, user_id=reg_a.json()["user"]["user_id"]
            )
            assert len(history) == 2

            # 5. Alice runs contract comparison & downloads PDF report
            cmp_resp = client.post(
                "/api/v1/comparisons/compare",
                headers=alice_headers,
                json={"document_a_id": doc_a, "document_b_id": doc_b},
            )
            assert cmp_resp.status_code == 201
            cmp_id = cmp_resp.json()["comparison_id"]

            rep_resp = client.post(
                f"/api/v1/reports/generate/{doc_a}",
                headers=alice_headers,
                json={"include_clauses": True, "include_risks": True, "comparison_id": cmp_id},
            )
            assert rep_resp.status_code == 201
            rep_id = rep_resp.json()["report_id"]

            dl = client.get(f"/api/v1/reports/{rep_id}/download", headers=alice_headers)
            assert dl.status_code == 200
            assert dl.content.startswith(b"%PDF-")
            with pymupdf.open(stream=dl.content, filetype="pdf") as pdf_doc:
                assert "AI Legal Document Analysis Report" in " ".join(
                    p.get_text() for p in pdf_doc
                )

            # 6. Bob's real JWT must be strictly isolated from EVERY Alice resource
            assert client.get("/api/v1/documents", headers=bob_headers).json()["total"] == 0
            assert client.get(f"/api/v1/documents/{doc_a}", headers=bob_headers).status_code == 404
            assert client.get("/api/v1/documents/jobs", headers=bob_headers).json()["total"] == 0
            assert (
                client.get(f"/api/v1/documents/jobs/{job_a}", headers=bob_headers).status_code == 404
            )
            assert client.delete(f"/api/v1/documents/{doc_a}", headers=bob_headers).status_code == 404

            assert client.get("/api/v1/chat/conversations", headers=bob_headers).json()["total"] == 0
            assert (
                client.get(f"/api/v1/chat/conversations/{conv_id}", headers=bob_headers).status_code
                == 404
            )
            bob_ask = client.post(
                "/api/v1/chat/ask",
                headers=bob_headers,
                json={"question": "Termination notice?", "document_ids": [doc_a]},
            )
            assert bob_ask.status_code == 200
            assert bob_ask.json()["insufficient_evidence"] is True

            assert client.get(f"/api/v1/analysis/{doc_a}", headers=bob_headers).status_code == 404
            assert (
                client.post(f"/api/v1/analysis/{doc_a}/clauses", headers=bob_headers).status_code
                == 404
            )
            assert client.get("/api/v1/comparisons", headers=bob_headers).json()["total"] == 0
            assert (
                client.get(f"/api/v1/comparisons/{cmp_id}", headers=bob_headers).status_code == 404
            )
            assert (
                client.post(
                    "/api/v1/comparisons/compare",
                    headers=bob_headers,
                    json={"document_a_id": doc_a, "document_b_id": doc_b},
                ).status_code
                == 404
            )
            assert client.get("/api/v1/reports", headers=bob_headers).json()["total"] == 0
            assert (
                client.get(f"/api/v1/reports/{rep_id}/download", headers=bob_headers).status_code
                == 404
            )
            assert (
                client.delete(f"/api/v1/reports/{rep_id}", headers=bob_headers).status_code == 404
            )

            # Bob can independently upload the exact same PDF without PK collision!
            bob_up = client.post(
                "/api/v1/documents/upload",
                headers=bob_headers,
                files={"file": ("bob_copy.pdf", pdf_bytes_a, "application/pdf")},
            )
            assert bob_up.status_code == 201
            bob_doc_id = bob_up.json()["document"]["document_id"]
            assert bob_doc_id == doc_a  # Same SHA-256 prefix, separate user scope!

            # 7. Alice deletes doc_a -> cascading SQL & file cleanup does NOT harm Bob's copy
            assert (
                client.delete(f"/api/v1/documents/{doc_a}", headers=alice_headers).status_code
                == 200
            )
            assert client.get(f"/api/v1/analysis/{doc_a}", headers=alice_headers).status_code == 404
            assert (
                client.get(f"/api/v1/reports/{rep_id}/download", headers=alice_headers).status_code
                == 404
            )
            assert (
                client.get(f"/api/v1/comparisons/{cmp_id}", headers=alice_headers).status_code
                == 404
            )
            # Bob's copy remains intact
            assert (
                client.get(f"/api/v1/documents/{bob_doc_id}", headers=bob_headers).status_code
                == 200
            )
    finally:
        pipeline.close()
        db.dispose()
