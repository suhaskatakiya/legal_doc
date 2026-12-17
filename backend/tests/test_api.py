"""FastAPI integration tests for Phase 10 document management and RAG chat endpoints."""

from pathlib import Path
from typing import Any

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_context
from app.embeddings import EmbeddingError
from app.generation import LLMQuotaExceededError, LLMTimeoutError, MissingAPIKeyError
from app.main import create_app
from app.retrieval import RetrievalAuthContext
from tests.test_pipeline import _GroundedMockLLM, _create_sample_pdf_bytes, _make_pipeline


def _build_test_client(tmp_path: Path, *, llm: Any = None) -> tuple[TestClient, Any]:
    pipeline = _make_pipeline(tmp_path, llm=llm)
    app = create_app(pipeline=pipeline)
    app.dependency_overrides[get_current_user_context] = lambda: RetrievalAuthContext(
        user_id="test_api_user", verified_by_server=True
    )
    return TestClient(app), pipeline


def test_openapi_docs_and_health_endpoints(tmp_path: Path) -> None:
    client, pipeline = _build_test_client(tmp_path)
    with client:
        assert client.get("/").status_code == 200
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "healthy"

        docs_resp = client.get("/docs")
        assert docs_resp.status_code == 200

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/v1/documents/upload" in paths
        assert "/api/v1/documents" in paths
        assert "/api/v1/documents/{document_id}" in paths
        assert "/api/v1/chat/ask" in paths
    pipeline.close()


def test_full_api_upload_list_get_ask_and_delete_workflow(tmp_path: Path) -> None:
    client, pipeline = _build_test_client(tmp_path)
    pdf_bytes = _create_sample_pdf_bytes()

    with client:
        # 1. Upload PDF
        upload_resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("employment.pdf", pdf_bytes, "application/pdf")},
        )
        assert upload_resp.status_code == 201
        up_data = upload_resp.json()
        assert up_data["indexing_status"] == "indexed"
        assert up_data["chunks_indexed"] >= 2
        doc_id = up_data["document"]["document_id"]
        # Internal file paths must never be exposed
        assert "stored_path" not in up_data["document"]

        # 2. List documents
        list_resp = client.get("/api/v1/documents")
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 1
        assert list_resp.json()["documents"][0]["document_id"] == doc_id

        # 3. Get document details
        get_resp = client.get(f"/api/v1/documents/{doc_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["filename"] == "employment.pdf"

        # 4. Ask grounded question
        ask_resp = client.post(
            "/api/v1/chat/ask",
            json={
                "question": "How many days written notice are required for termination?",
                "document_ids": [doc_id],
            },
        )
        assert ask_resp.status_code == 200
        chat_data = ask_resp.json()
        assert "30 days" in chat_data["answer"]
        assert len(chat_data["citations"]) == 1
        assert chat_data["citations"][0]["page_number"] == 2
        assert len(chat_data["supporting_evidence"]) >= 1
        assert chat_data["insufficient_evidence"] is False
        assert chat_data["model_metadata"]["model_name"] == "gemini-3.5-flash-lite"

        # 5. Duplicate upload returns 409; replace_existing=true returns 201
        dup_resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("employment.pdf", pdf_bytes, "application/pdf")},
        )
        assert dup_resp.status_code == 409
        assert dup_resp.json()["error_code"] == "duplicate_document"

        reup_resp = client.post(
            "/api/v1/documents/upload?replace_existing=true",
            files={"file": ("employment.pdf", pdf_bytes, "application/pdf")},
        )
        assert reup_resp.status_code == 201
        assert reup_resp.json()["replaced_existing"] is True

        # 6. Delete document
        del_resp = client.delete(f"/api/v1/documents/{doc_id}")
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True

        assert client.get(f"/api/v1/documents/{doc_id}").status_code == 404

        # 7. Ask after delete -> insufficient_evidence=True
        empty_ask = client.post(
            "/api/v1/chat/ask",
            json={"question": "What is the termination notice?"},
        )
        assert empty_ask.status_code == 200
        assert empty_ask.json()["insufficient_evidence"] is True
    pipeline.close()


def test_api_user_isolation_and_spoofing_protection(tmp_path: Path) -> None:
    pipeline = _make_pipeline(tmp_path)
    app = create_app(pipeline=pipeline)
    pdf_bytes = _create_sample_pdf_bytes()

    current_user = {"id": "user_alice"}
    app.dependency_overrides[get_current_user_context] = lambda: RetrievalAuthContext(
        user_id=current_user["id"], verified_by_server=True
    )

    with TestClient(app) as client:
        # Alice uploads
        up = client.post(
            "/api/v1/documents/upload",
            files={"file": ("alice.pdf", pdf_bytes, "application/pdf")},
        )
        doc_id = up.json()["document"]["document_id"]

        # Client cannot inject user_id into /chat/ask payload
        spoof = client.post(
            "/api/v1/chat/ask",
            json={"question": "Salary?", "user_id": "user_alice"},
        )
        assert spoof.status_code == 422

        # Switch authenticated user to Bob
        current_user["id"] = "user_bob"
        assert client.get("/api/v1/documents").json()["total"] == 0
        assert client.get(f"/api/v1/documents/{doc_id}").status_code == 404
        assert client.delete(f"/api/v1/documents/{doc_id}").status_code == 404

        bob_chat = client.post(
            "/api/v1/chat/ask",
            json={"question": "Termination notice?", "document_ids": [doc_id]},
        )
        assert bob_chat.status_code == 200
        assert bob_chat.json()["insufficient_evidence"] is True
        assert bob_chat.json()["citations"] == []
    pipeline.close()


def test_api_validation_and_safe_error_responses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, pipeline = _build_test_client(tmp_path)

    with client:
        # Unsupported file type
        bad_ext = client.post(
            "/api/v1/documents/upload",
            files={"file": ("script.py", b"print(1)", "text/plain")},
        )
        assert bad_ext.status_code == 400
        assert bad_ext.json()["error_code"] == "unsupported_file_type"

        # Empty file
        empty_up = client.post(
            "/api/v1/documents/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
        )
        assert empty_up.status_code == 400

        # Corrupted PDF
        corrupt_up = client.post(
            "/api/v1/documents/upload",
            files={"file": ("bad.pdf", b"not-a-pdf", "application/pdf")},
        )
        assert corrupt_up.status_code == 422

        # Invalid chat inputs
        assert client.post("/api/v1/chat/ask", json={"question": "   "}).status_code == 400
        assert (
            client.post(
                "/api/v1/chat/ask",
                json={"question": "What are the terms?", "document_ids": []},
            ).status_code
            == 400
        )

        # Upload a real doc to exercise generation & retrieval errors cleanly
        pdf_bytes = _create_sample_pdf_bytes()
        client.post(
            "/api/v1/documents/upload",
            files={"file": ("contract.pdf", pdf_bytes, "application/pdf")},
        )

        # Missing API key -> 503 without secret details
        monkeypatch.setattr(
            pipeline.generation_service,
            "generate_answer",
            lambda *a, **kw: (_ for _ in ()).throw(MissingAPIKeyError("Missing key")),
        )
        r503 = client.post("/api/v1/chat/ask", json={"question": "Termination?"})
        assert r503.status_code == 503
        assert r503.json()["error_code"] == "llm_not_configured"

        # Timeout -> 504
        monkeypatch.setattr(
            pipeline.generation_service,
            "generate_answer",
            lambda *a, **kw: (_ for _ in ()).throw(LLMTimeoutError("Timed out")),
        )
        assert client.post("/api/v1/chat/ask", json={"question": "Termination?"}).status_code == 504

        # Quota exceeded -> 429
        monkeypatch.setattr(
            pipeline.generation_service,
            "generate_answer",
            lambda *a, **kw: (_ for _ in ()).throw(LLMQuotaExceededError("Quota exceeded")),
        )
        assert client.post("/api/v1/chat/ask", json={"question": "Termination?"}).status_code == 429

        # Embedding/storage failure with internal Windows path never leaks path to user
        monkeypatch.setattr(
            pipeline.retrieval_pipeline,
            "retrieve",
            lambda *a, **kw: (_ for _ in ()).throw(
                EmbeddingError(r"Internal crash at C:\Users\SUHAS\secret\model.bin")
            ),
        )
        err_resp = client.post("/api/v1/chat/ask", json={"question": "Termination?"})
        assert err_resp.status_code == 503
        assert r"C:\Users" not in err_resp.text
        assert "model.bin" not in err_resp.text
    pipeline.close()
