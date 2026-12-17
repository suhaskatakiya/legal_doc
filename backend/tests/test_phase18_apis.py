"""Phase 18 remaining backend API tests (profile, password rotation, document viewer, history, report metadata)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.chunking import LegalChunker
from app.config import settings
from app.database import DatabaseManager, DocumentORM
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

PHASE18_JWT_SECRET = "phase18-api-test-secret-key-at-least-32-chars"


def test_phase18_remaining_apis_and_two_user_security(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "APP_ENV", "test")
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ALLOW_LOCAL_DEV_AUTH_FALLBACK", False)
    monkeypatch.setattr(settings, "PERSISTENCE_BACKEND", "sql")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", PHASE18_JWT_SECRET)
    monkeypatch.setattr(settings, "BCRYPT_ROUNDS", 4)
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "REPORTS_DIR", tmp_path / "reports")

    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'phase18.db').as_posix()}",
        auto_create_tables=True,
    )
    pipeline = RAGPipeline(
        db_manager=db,
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="phase18_col",
            vector_size=6,
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=_Batch3RouterMockLLM(),
    )
    app = create_app(pipeline=pipeline)
    pdf_bytes = _create_sample_pdf_bytes()

    try:
        with TestClient(app) as client:
            # 1. OpenAPI lists all Phase 18 endpoints
            paths = set(client.get("/openapi.json").json()["paths"].keys())
            for expected in (
                "/api/v1/auth/me",
                "/api/v1/auth/change-password",
                "/api/v1/documents/{document_id}/chunks",
                "/api/v1/documents/{document_id}/download",
                "/api/v1/chat/conversations/{conversation_id}",
                "/api/v1/analysis/{document_id}/history",
                "/api/v1/reports/{report_id}",
            ):
                assert expected in paths

            # 2. Register Alice & Bob
            reg_a = client.post(
                "/api/v1/auth/register",
                json={"email": "alice18@example.com", "password": "Password123", "full_name": "Alice A"},
            )
            assert reg_a.status_code == 201
            alice_id = reg_a.json()["user"]["user_id"]
            alice_headers = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

            reg_b = client.post(
                "/api/v1/auth/register",
                json={"email": "bob18@example.com", "password": "Password123"},
            )
            bob_headers = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

            # 3. Profile update & password change
            patch_me = client.patch(
                "/api/v1/auth/me",
                headers=alice_headers,
                json={"full_name": "Alice Counsel"},
            )
            assert patch_me.status_code == 200
            assert patch_me.json()["full_name"] == "Alice Counsel"
            # Extra/spoofed fields rejected
            assert (
                client.patch(
                    "/api/v1/auth/me",
                    headers=alice_headers,
                    json={"full_name": "Alice", "email": "hack@evil.com"},
                ).status_code
                == 422
            )

            # Wrong current password -> 401
            bad_pw = client.post(
                "/api/v1/auth/change-password",
                headers=alice_headers,
                json={"current_password": "WrongPassword1", "new_password": "NewPassword1"},
            )
            assert bad_pw.status_code == 401

            # Too-short password -> 422 (schema); 8+ char missing digit -> 400 (policy)
            short_pw = client.post(
                "/api/v1/auth/change-password",
                headers=alice_headers,
                json={"current_password": "Password123", "new_password": "weak"},
            )
            assert short_pw.status_code == 422
            weak_pw = client.post(
                "/api/v1/auth/change-password",
                headers=alice_headers,
                json={"current_password": "Password123", "new_password": "onlyletters"},
            )
            assert weak_pw.status_code == 400

            # Valid password change -> old fails, new succeeds
            ok_pw = client.post(
                "/api/v1/auth/change-password",
                headers=alice_headers,
                json={"current_password": "Password123", "new_password": "NewPassword9"},
            )
            assert ok_pw.status_code == 200
            assert (
                client.post(
                    "/api/v1/auth/login",
                    json={"email": "alice18@example.com", "password": "Password123"},
                ).status_code
                == 401
            )
            assert (
                client.post(
                    "/api/v1/auth/login",
                    json={"email": "alice18@example.com", "password": "NewPassword9"},
                ).status_code
                == 200
            )

            # 4. Document upload, chunk viewer, and file download
            up = client.post(
                "/api/v1/documents/upload",
                headers=alice_headers,
                files={"file": ("employment.pdf", pdf_bytes, "application/pdf")},
            )
            assert up.status_code == 201
            doc_id = up.json()["document"]["document_id"]

            chunks_resp = client.get(f"/api/v1/documents/{doc_id}/chunks", headers=alice_headers)
            assert chunks_resp.status_code == 200
            chunks_data = chunks_resp.json()
            assert chunks_data["total_chunks"] >= 2
            assert chunks_data["chunks"][0]["chunk_index"] == 0
            assert "145,000" in chunks_data["chunks"][0]["text"]

            dl_doc = client.get(f"/api/v1/documents/{doc_id}/download", headers=alice_headers)
            assert dl_doc.status_code == 200
            assert dl_doc.headers["content-type"] == "application/pdf"
            assert dl_doc.headers["x-content-type-options"] == "nosniff"
            assert dl_doc.content.startswith(b"%PDF-")

            # 5. Conversation rename
            conv_id = client.post(
                "/api/v1/chat/conversations",
                headers=alice_headers,
                json={"document_ids": [doc_id]},
            ).json()["conversation_id"]
            renamed = client.patch(
                f"/api/v1/chat/conversations/{conv_id}",
                headers=alice_headers,
                json={"title": "Employment Termination Review"},
            )
            assert renamed.status_code == 200
            assert renamed.json()["title"] == "Employment Termination Review"

            # 6. Analysis history & delete
            assert client.post(f"/api/v1/analysis/{doc_id}/run", headers=alice_headers).status_code == 200
            assert (
                client.post(
                    f"/api/v1/analysis/{doc_id}/run?force_refresh=true", headers=alice_headers
                ).status_code
                == 200
            )
            hist = client.get(f"/api/v1/analysis/{doc_id}/history", headers=alice_headers)
            assert hist.status_code == 200
            assert hist.json()["total"] == 2

            # 7. Report single metadata GET
            rep_id = client.post(
                f"/api/v1/reports/generate/{doc_id}",
                headers=alice_headers,
                json={"include_clauses": True, "include_risks": True},
            ).json()["report_id"]
            rep_get = client.get(f"/api/v1/reports/{rep_id}", headers=alice_headers)
            assert rep_get.status_code == 200
            assert rep_get.json()["report_id"] == rep_id
            assert "stored_path" not in rep_get.json()

            # 8. Cross-user isolation on every new Phase 18 endpoint
            assert client.get(f"/api/v1/documents/{doc_id}/chunks", headers=bob_headers).status_code == 404
            assert client.get(f"/api/v1/documents/{doc_id}/download", headers=bob_headers).status_code == 404
            assert (
                client.patch(
                    f"/api/v1/chat/conversations/{conv_id}",
                    headers=bob_headers,
                    json={"title": "Hijack"},
                ).status_code
                == 404
            )
            assert client.get(f"/api/v1/analysis/{doc_id}/history", headers=bob_headers).status_code == 404
            assert client.delete(f"/api/v1/analysis/{doc_id}", headers=bob_headers).status_code == 404
            assert client.get(f"/api/v1/reports/{rep_id}", headers=bob_headers).status_code == 404

            # Alice clears analysis cleanly
            del_anl = client.delete(f"/api/v1/analysis/{doc_id}", headers=alice_headers)
            assert del_anl.status_code == 200
            assert del_anl.json()["deleted"] is True
            assert client.get(f"/api/v1/analysis/{doc_id}/history", headers=alice_headers).json()["total"] == 0

            # Path traversal tampering in stored_path rejected cleanly with 403
            with db.session_scope() as session:
                row = session.get(DocumentORM, (alice_id, doc_id))
                assert row is not None
                row.stored_path = str(tmp_path / "outside_escape.pdf")
            assert client.get(f"/api/v1/documents/{doc_id}/download", headers=alice_headers).status_code == 403
    finally:
        pipeline.close()
        db.dispose()
