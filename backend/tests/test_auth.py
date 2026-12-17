"""Phase 18 Authentication Slice tests (bcrypt, PyJWT, fail-closed config, protected routes)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.auth import (
    AuthConfigurationError,
    AuthService,
    AuthenticationFailedError,
    InactiveUserError,
    PasswordValidationError,
    create_access_token,
    decode_access_token,
    hash_password,
    validate_jwt_configuration,
    verify_password,
)
from app.chunking import LegalChunker
from app.config import Settings, settings
from app.database import DatabaseManager, SQLUserStore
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

TEST_JWT_SECRET = "unit-test-strong-secret-key-at-least-32-chars"


def _make_auth_app(tmp_path: Path) -> tuple[TestClient, RAGPipeline, DatabaseManager]:
    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'auth.db').as_posix()}",
        auto_create_tables=True,
    )
    pipeline = RAGPipeline(
        db_manager=db,
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="auth_test_col",
            vector_size=6,
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=_GroundedMockLLM(),
    )
    app = create_app(pipeline=pipeline)
    return TestClient(app), pipeline, db


def test_password_hashing_verification_and_strength_rules() -> None:
    hashed = hash_password("SecurePass123", rounds=4)
    assert hashed.startswith("$2")
    assert hashed != "SecurePass123"
    assert verify_password("SecurePass123", hashed) is True
    assert verify_password("WrongPass123", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password("SecurePass123", "not-a-bcrypt-hash") is False

    for bad in ("short1", "NoDigitsHere", "123456789", "A" * 73 + "1"):
        with pytest.raises(PasswordValidationError):
            hash_password(bad, rounds=4)


def test_production_config_fails_closed_when_jwt_or_auth_insecure() -> None:
    with pytest.raises(AuthConfigurationError):
        validate_jwt_configuration(
            Settings(APP_ENV="production", DEBUG=False, AUTH_REQUIRED=False, JWT_SECRET_KEY=TEST_JWT_SECRET)
        )
    with pytest.raises(AuthConfigurationError):
        validate_jwt_configuration(
            Settings(
                APP_ENV="production",
                DEBUG=False,
                AUTH_REQUIRED=True,
                ALLOW_LOCAL_DEV_AUTH_FALLBACK=True,
                JWT_SECRET_KEY=TEST_JWT_SECRET,
            )
        )
    with pytest.raises(AuthConfigurationError):
        validate_jwt_configuration(
            Settings(APP_ENV="production", DEBUG=False, AUTH_REQUIRED=True, JWT_SECRET_KEY="too-short")
        )
    with pytest.raises(AuthConfigurationError):
        validate_jwt_configuration(
            Settings(APP_ENV="production", DEBUG=False, AUTH_REQUIRED=True, JWT_SECRET_KEY="changeme" * 5)
        )
    with pytest.raises(AuthConfigurationError):
        validate_jwt_configuration(
            Settings(APP_ENV="production", DEBUG=False, AUTH_REQUIRED=True, JWT_SECRET_KEY="a" * 40)
        )

    key, alg, mins = validate_jwt_configuration(
        Settings(APP_ENV="production", DEBUG=False, AUTH_REQUIRED=True, JWT_SECRET_KEY=TEST_JWT_SECRET)
    )
    assert key == TEST_JWT_SECRET
    assert alg == "HS256"
    assert mins == 60


def test_jwt_signature_expiration_alg_none_and_disabled_user(tmp_path: Path) -> None:
    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'jwt_unit.db').as_posix()}",
        auto_create_tables=True,
    )
    try:
        user_store = SQLUserStore(db)
        cfg = Settings(
            APP_ENV="test",
            AUTH_REQUIRED=True,
            JWT_SECRET_KEY=TEST_JWT_SECRET,
            BCRYPT_ROUNDS=4,
        )
        svc = AuthService(user_store, cfg=cfg)
        user, token, _ = svc.register(
            email="alice@example.com", password="Password123", full_name="Alice"
        )

        # Valid token succeeds
        authed_user, ctx = svc.authenticate_token(token)
        assert authed_user.user_id == user.user_id
        assert ctx.user_id == user.user_id
        assert ctx.verified_by_server is True

        # Wrong signature rejected
        with pytest.raises(AuthenticationFailedError):
            decode_access_token(token, secret_key="wrong-secret-key-at-least-32-chars", algorithm="HS256")

        # Expired token rejected
        expired_payload = {
            "sub": user.user_id,
            "email": user.email,
            "token_type": "access",
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        }
        expired_tok = jwt.encode(expired_payload, TEST_JWT_SECRET, algorithm="HS256")
        with pytest.raises(AuthenticationFailedError):
            decode_access_token(expired_tok, secret_key=TEST_JWT_SECRET, algorithm="HS256")

        # Unsigned alg=none rejected
        unsigned_tok = jwt.encode(expired_payload | {"exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp())}, "", algorithm="none")
        with pytest.raises(AuthenticationFailedError):
            decode_access_token(unsigned_tok, secret_key=TEST_JWT_SECRET, algorithm="HS256")

        # Non-access token_type rejected
        refresh_tok = jwt.encode(
            {
                "sub": user.user_id,
                "token_type": "refresh",
                "iat": int(datetime.now(timezone.utc).timestamp()),
                "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
            },
            TEST_JWT_SECRET,
            algorithm="HS256",
        )
        with pytest.raises(AuthenticationFailedError):
            decode_access_token(refresh_tok, secret_key=TEST_JWT_SECRET, algorithm="HS256")

        # Wrong password rejected
        with pytest.raises(AuthenticationFailedError):
            svc.login(email="alice@example.com", password="WrongPassword1")

        # Disabled account rejected on both login and bearer token reuse
        user_store.set_active_status(user.user_id, is_active=False)
        with pytest.raises(InactiveUserError):
            svc.login(email="alice@example.com", password="Password123")
        with pytest.raises(InactiveUserError):
            svc.authenticate_token(token)
    finally:
        db.dispose()


def test_auth_endpoints_and_protected_route_enforcement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "APP_ENV", "test")
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ALLOW_LOCAL_DEV_AUTH_FALLBACK", False)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "BCRYPT_ROUNDS", 4)

    client, pipeline, db = _make_auth_app(tmp_path)
    try:
        with client:
            # All protected routes reject unauthenticated calls (never silently default to local_dev_user)
            protected_gets = [
                "/api/v1/auth/me",
                "/api/v1/documents",
                "/api/v1/documents/jobs",
                "/api/v1/chat/conversations",
                "/api/v1/comparisons",
                "/api/v1/reports",
            ]
            for route in protected_gets:
                r = client.get(route, headers={"X-User-Id": "local_dev_user"})
                assert r.status_code == 401, f"{route} returned {r.status_code}"
                assert "bearer" in r.headers.get("www-authenticate", "").lower()

            # Protected POSTs reject missing auth too
            for route, body in [
                ("/api/v1/chat/ask", {"question": "Salary?"}),
                ("/api/v1/analysis/doc1/clauses", None),
                ("/api/v1/comparisons/compare", {"document_a_id": "a", "document_b_id": "b"}),
                ("/api/v1/reports/generate/doc1", None),
            ]:
                r = client.post(route, json=body)
                assert r.status_code == 401, f"{route} returned {r.status_code}"

            # Register Alice
            reg = client.post(
                "/api/v1/auth/register",
                json={"email": "Alice@Example.com", "password": "Password123", "full_name": "Alice Law"},
            )
            assert reg.status_code == 201
            reg_data = reg.json()
            assert reg_data["token_type"] == "bearer"
            assert reg_data["user"]["email"] == "alice@example.com"
            assert "password_hash" not in reg_data["user"]
            token = reg_data["access_token"]

            # Duplicate email -> 409
            dup = client.post(
                "/api/v1/auth/register",
                json={"email": "alice@example.com", "password": "Password123"},
            )
            assert dup.status_code == 409

            # /auth/me succeeds with valid bearer JWT
            me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me.status_code == 200
            assert me.json()["email"] == "alice@example.com"

            # Invalid password -> 401
            bad_login = client.post(
                "/api/v1/auth/login",
                json={"email": "alice@example.com", "password": "BadPassword9"},
            )
            assert bad_login.status_code == 401

            # Valid login -> 200
            good_login = client.post(
                "/api/v1/auth/login",
                json={"email": "alice@example.com", "password": "Password123"},
            )
            assert good_login.status_code == 200
            fresh_token = good_login.json()["access_token"]

            # Deactivate Alice -> existing token returns 403
            pipeline.user_store.set_active_status(reg_data["user"]["user_id"], is_active=False)  # type: ignore[union-attr]
            disabled_me = client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh_token}"}
            )
            assert disabled_me.status_code == 403
    finally:
        pipeline.close()
        db.dispose()
