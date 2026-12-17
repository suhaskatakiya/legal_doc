"""Phase 20 Security Hardening tests (slowapi rate limiting, security headers, production guards)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.chunking import LegalChunker
from app.config import Settings, settings
from app.database import DatabaseManager
from app.embeddings import EmbeddingService
from app.main import create_app
from app.pipeline import RAGPipeline
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever
from app.vectorstore import QdrantVectorStore
from tests.test_pipeline import (
    _DeterministicConceptEmbedder,
    _DeterministicCrossEncoder,
    _GroundedMockLLM,
)

SEC20_JWT_SECRET = "phase20-security-test-secret-key-at-least-32-chars"


def _make_sec_client(tmp_path: Path) -> tuple[TestClient, RAGPipeline, DatabaseManager]:
    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'sec20.db').as_posix()}",
        auto_create_tables=True,
    )
    pipeline = RAGPipeline(
        db_manager=db,
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="sec20_col",
            vector_size=6,
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=_GroundedMockLLM(),
    )
    app = create_app(pipeline=pipeline)
    return TestClient(app), pipeline, db


def test_security_headers_and_auth_no_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "APP_ENV", "test")
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", SEC20_JWT_SECRET)
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)

    client, pipeline, db = _make_sec_client(tmp_path)
    try:
        with client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.headers["x-content-type-options"] == "nosniff"
            assert health.headers["x-frame-options"] == "DENY"
            assert health.headers["referrer-policy"] == "no-referrer"
            assert "content-security-policy" in health.headers

            docs = client.get("/docs")
            assert docs.status_code == 200
            assert "default-src 'none'" not in docs.headers.get("content-security-policy", "")

            auth_resp = client.get("/api/v1/auth/me")
            assert auth_resp.status_code == 401
            assert auth_resp.headers["cache-control"] == "no-store"
    finally:
        pipeline.close()
        db.dispose()


def test_slowapi_rate_limiting_enforces_429_on_auth_burst(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "APP_ENV", "test")
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", SEC20_JWT_SECRET)
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_AUTH", "2/minute")

    client, pipeline, db = _make_sec_client(tmp_path)
    try:
        with client:
            r1 = client.post(
                "/api/v1/auth/login",
                json={"email": "nobody@example.com", "password": "Password1"},
            )
            r2 = client.post(
                "/api/v1/auth/login",
                json={"email": "nobody@example.com", "password": "Password1"},
            )
            r3 = client.post(
                "/api/v1/auth/login",
                json={"email": "nobody@example.com", "password": "Password1"},
            )
            assert r1.status_code == 401
            assert r2.status_code == 401
            assert r3.status_code == 429
            assert r3.json()["error_code"] == "rate_limit_exceeded"
            assert r3.headers.get("retry-after") == "60"
    finally:
        pipeline.close()
        db.dispose()


def test_production_hardening_rejects_debug_wildcard_cors_and_disabled_rate_limit() -> None:
    valid_kwargs = {
        "APP_ENV": "production",
        "DEBUG": False,
        "AUTH_REQUIRED": True,
        "ALLOW_LOCAL_DEV_AUTH_FALLBACK": False,
        "RATE_LIMIT_ENABLED": True,
        "CORS_ORIGINS": "https://app.lexguard.example",
        "JWT_SECRET_KEY": SEC20_JWT_SECRET,
    }
    Settings(**valid_kwargs).validate_runtime_security()

    with pytest.raises(ValueError, match="DEBUG"):
        Settings(**(valid_kwargs | {"DEBUG": True})).validate_runtime_security()

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(**(valid_kwargs | {"CORS_ORIGINS": "*"})).validate_runtime_security()

    with pytest.raises(ValueError, match="RATE_LIMIT_ENABLED"):
        Settings(**(valid_kwargs | {"RATE_LIMIT_ENABLED": False})).validate_runtime_security()
