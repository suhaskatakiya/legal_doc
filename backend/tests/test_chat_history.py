"""Phase 11 independent tests for document chat, follow-up questions, and conversation history."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from app.api.dependencies import get_current_user_context
from app.generation import LLMGenerationResult
from app.main import create_app
from app.pipeline import (
    ConversationNotFoundError,
    DocumentNotFoundPipelineError,
    LocalConversationStore,
    LocalDocumentStore,
    RAGPipeline,
    contextualize_followup_query,
)
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever, RetrievalAuthContext
from app.vectorstore import QdrantVectorStore
from app.chunking import LegalChunker
from app.embeddings import EmbeddingService
from tests.test_pipeline import (
    _DeterministicConceptEmbedder,
    _DeterministicCrossEncoder,
    _create_sample_pdf_bytes,
)


class _ConversationalMockLLM:
    """Mock LLM tracking conversation_history and answering follow-ups with valid citations."""

    provider_name = "mock_gemini"
    model_name = "gemini-3.5-flash-lite"
    temperature = 0.1
    max_output_tokens = 1500

    def __init__(self) -> None:
        self.prompts: list[str] = []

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
        self.prompts.append(user_prompt)
        if "how often" in user_prompt.lower():
            payload = {
                "answer": "Salary is payable in bi-weekly installments [S1].",
                "cited_source_ids": ["S1"],
                "claims": [{"statement": "Payable in bi-weekly installments.", "source_ids": ["S1"]}],
                "insufficient_evidence": False,
            }
        else:
            payload = {
                "answer": "The annual salary is $145,000 [S1].",
                "cited_source_ids": ["S1"],
                "claims": [{"statement": "Annual salary is $145,000.", "source_ids": ["S1"]}],
                "insufficient_evidence": False,
            }
        return LLMGenerationResult(
            raw_text=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
            finish_reason="STOP",
            prompt_tokens=100,
            output_tokens=25,
            latency_ms=10.0,
        )


def _make_chat_pipeline(tmp_path: Path, llm: Any = None) -> RAGPipeline:
    return RAGPipeline(
        document_store=LocalDocumentStore(
            upload_dir=tmp_path / "uploads",
            registry_path=tmp_path / "docs.json",
        ),
        conversation_store=LocalConversationStore(
            registry_path=tmp_path / "convs.json",
        ),
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="phase11_col",
            vector_size=6,
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=llm or _ConversationalMockLLM(),
    )


def test_contextualize_followup_query() -> None:
    from app.pipeline import ChatMessage

    history = [ChatMessage(message_id="m1", role="user", content="What is the annual salary?")]
    assert "What is the annual salary?" in contextualize_followup_query("How often is it paid?", history)
    long_independent = "Explain all indemnification and intellectual property obligations in detail."
    assert contextualize_followup_query(long_independent, history) == long_independent


def test_conversation_history_persistence_and_followup_chat(tmp_path: Path) -> None:
    mock_llm = _ConversationalMockLLM()
    pipeline = _make_chat_pipeline(tmp_path, llm=mock_llm)
    alice = RetrievalAuthContext(user_id="user_alice", verified_by_server=True)
    pdf_bytes = _create_sample_pdf_bytes()

    try:
        up = pipeline.ingest_upload("employment.pdf", pdf_bytes, authorized_user=alice)
        doc_id = up.document.document_id

        # Cannot create conversation pinned to nonexistent document
        with pytest.raises(DocumentNotFoundPipelineError):
            pipeline.create_conversation(authorized_user=alice, document_ids=["missing_doc"])

        conv = pipeline.create_conversation(
            authorized_user=alice,
            title="Employment Salary Review",
            document_ids=[doc_id],
        )

        # Turn 1
        r1, conv_id1, msg_id1 = pipeline.ask_with_history(
            "What is the annual salary?",
            authorized_user=alice,
            conversation_id=conv.conversation_id,
        )
        assert conv_id1 == conv.conversation_id
        assert msg_id1 is not None
        assert "$145,000" in r1.answer
        assert len(r1.citations) == 1

        # Turn 2 follow-up using pronoun "it"
        r2, _, _ = pipeline.ask_with_history(
            "How often is it paid?",
            authorized_user=alice,
            conversation_id=conv.conversation_id,
        )
        assert "bi-weekly" in r2.answer
        # Verify prior history was included in Turn 2 prompt inside <conversation_history>
        assert "<conversation_history>" in mock_llm.prompts[1]
        assert "What is the annual salary?" in mock_llm.prompts[1]

        fetched = pipeline.get_conversation(conv.conversation_id, authorized_user=alice)
        assert len(fetched.messages) == 4
        assert fetched.messages[0].role == "user"
        assert fetched.messages[1].role == "assistant"
        assert len(fetched.messages[1].citations) == 1
    finally:
        pipeline.close()

    # Reload after simulated restart and verify history survived
    reloaded = _make_chat_pipeline(tmp_path)
    try:
        convs = reloaded.list_conversations(authorized_user=alice)
        assert len(convs) == 1
        assert len(convs[0].messages) == 4
    finally:
        reloaded.close()


def test_conversation_api_and_cross_user_isolation(tmp_path: Path) -> None:
    pipeline = _make_chat_pipeline(tmp_path)
    app = create_app(pipeline=pipeline)
    pdf_bytes = _create_sample_pdf_bytes()
    current_user = {"id": "user_alice"}
    app.dependency_overrides[get_current_user_context] = lambda: RetrievalAuthContext(
        user_id=current_user["id"], verified_by_server=True
    )

    with TestClient(app) as client:
        up = client.post(
            "/api/v1/documents/upload",
            files={"file": ("employment.pdf", pdf_bytes, "application/pdf")},
        )
        doc_id = up.json()["document"]["document_id"]

        conv_resp = client.post(
            "/api/v1/chat/conversations",
            json={"document_ids": [doc_id]},
        )
        assert conv_resp.status_code == 201
        conv_id = conv_resp.json()["conversation_id"]

        ask_resp = client.post(
            "/api/v1/chat/ask",
            json={"question": "What is the annual salary?", "conversation_id": conv_id},
        )
        assert ask_resp.status_code == 200
        assert ask_resp.json()["conversation_id"] == conv_id
        assert ask_resp.json()["message_id"] is not None

        # Auto-title updated from first question
        detail = client.get(f"/api/v1/chat/conversations/{conv_id}")
        assert detail.status_code == 200
        assert "What is the annual salary?" in detail.json()["title"]
        assert len(detail.json()["messages"]) == 2

        # Switch to Bob -> Bob cannot view, ask in, or delete Alice's conversation
        current_user["id"] = "user_bob"
        assert client.get("/api/v1/chat/conversations").json()["total"] == 0
        assert client.get(f"/api/v1/chat/conversations/{conv_id}").status_code == 404
        assert (
            client.post(
                "/api/v1/chat/ask",
                json={"question": "Tell me salary", "conversation_id": conv_id},
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/chat/conversations/{conv_id}").status_code == 404

        # Switch back to Alice -> delete succeeds
        current_user["id"] = "user_alice"
        assert client.delete(f"/api/v1/chat/conversations/{conv_id}").status_code == 200
        assert client.get(f"/api/v1/chat/conversations/{conv_id}").status_code == 404
    pipeline.close()
