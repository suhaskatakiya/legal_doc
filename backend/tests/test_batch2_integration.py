"""Batch 2 integration tests across Phases 11, 12, and 13 (Chat + Clauses + Risks + API)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_context
from app.chunking import LegalChunker
from app.embeddings import EmbeddingService
from app.generation import LLMGenerationResult
from app.legal_analysis import LocalAnalysisStore
from app.main import create_app
from app.pipeline import LocalConversationStore, LocalDocumentStore, RAGPipeline
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever, RetrievalAuthContext
from app.vectorstore import QdrantVectorStore
from tests.test_pipeline import (
    _DeterministicConceptEmbedder,
    _DeterministicCrossEncoder,
    _create_sample_pdf_bytes,
)


class _Batch2RouterMockLLM:
    """Routes prompts cleanly between Q&A chat, clause extraction, and risk screening."""

    provider_name = "mock_gemini"
    model_name = "gemini-3.5-flash-lite"
    temperature = 0.1
    max_output_tokens = 1500

    def __init__(self) -> None:
        self.call_count = 0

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
        self.call_count += 1
        if "Clause Extraction Assistant" in system_instruction:
            payload = {
                "clauses": [
                    {
                        "category": "payment",
                        "title": "Annual Salary",
                        "summary": "Annual salary is $145,000 paid bi-weekly.",
                        "clause_text": "Annual salary is $145,000 paid bi-weekly.",
                        "source_id": "S1",
                    },
                    {
                        "category": "termination",
                        "title": "Termination Notice",
                        "summary": "Either party may terminate on 30 days written notice.",
                        "clause_text": "Either party may terminate upon 30 days prior written notice.",
                        "source_id": "S2",
                    },
                ]
            }
        elif "Risk Screening Assistant" in system_instruction:
            payload = {
                "overall_screening_note": "Preliminary review recommends checking missing confidentiality and governing law clauses.",
                "potentially_missing_clauses": ["confidentiality", "governing_law"],
                "findings": [
                    {
                        "severity": "Medium",
                        "category": "potentially_missing_clause",
                        "title": "Confidentiality clause not observed",
                        "explanation": "No confidentiality obligation was observed in the uploaded excerpts.",
                        "source_id": None,
                        "reason_for_human_review": "Employment agreements typically protect proprietary information.",
                        "questions_for_lawyer": ["Should a confidentiality or NDA clause be added?"],
                    },
                    {
                        "severity": "Low",
                        "category": "unusual_termination",
                        "title": "Review termination notice window",
                        "explanation": "30-day termination notice applies equally to both parties.",
                        "source_id": "S2",
                        "reason_for_human_review": "Confirm whether 30 days matches company transition needs.",
                        "questions_for_lawyer": ["Is 30 days notice sufficient for handover?"],
                    },
                ],
            }
        else:
            payload = {
                "answer": "Based on the contract, termination requires 30 days prior written notice [S1].",
                "cited_source_ids": ["S1"],
                "claims": [{"statement": "30 days prior written notice.", "source_ids": ["S1"]}],
                "insufficient_evidence": False,
            }

        return LLMGenerationResult(
            raw_text=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
            finish_reason="STOP",
            prompt_tokens=140,
            output_tokens=90,
            latency_ms=20.0,
        )


def test_batch2_end_to_end_upload_chat_clauses_risks_and_cleanup(tmp_path: Path) -> None:
    mock_llm = _Batch2RouterMockLLM()
    pipeline = RAGPipeline(
        document_store=LocalDocumentStore(
            upload_dir=tmp_path / "uploads",
            registry_path=tmp_path / "docs.json",
        ),
        conversation_store=LocalConversationStore(
            registry_path=tmp_path / "convs.json",
        ),
        analysis_store=LocalAnalysisStore(
            registry_path=tmp_path / "analysis.json",
        ),
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(model=_DeterministicConceptEmbedder(), expected_dimension=6),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="batch2_int_col",
            vector_size=6,
        ),
        bm25_retriever=BM25Retriever(),
        reranker=CrossEncoderReranker(model=_DeterministicCrossEncoder(), enabled=True),
        llm_client=mock_llm,
    )
    app = create_app(pipeline=pipeline)
    current_user = {"id": "user_alice"}
    app.dependency_overrides[get_current_user_context] = lambda: RetrievalAuthContext(
        user_id=current_user["id"], verified_by_server=True
    )
    pdf_bytes = _create_sample_pdf_bytes()

    with TestClient(app) as client:
        # 1. OpenAPI lists all Phase 10-13 endpoints
        openapi_paths = set(client.get("/openapi.json").json()["paths"].keys())
        for expected in (
            "/api/v1/chat/conversations",
            "/api/v1/chat/conversations/{conversation_id}",
            "/api/v1/analysis/{document_id}/clauses",
            "/api/v1/analysis/{document_id}/risks",
            "/api/v1/analysis/{document_id}/run",
            "/api/v1/analysis/{document_id}",
        ):
            assert expected in openapi_paths

        # 2. Upload document
        up = client.post(
            "/api/v1/documents/upload",
            files={"file": ("employment.pdf", pdf_bytes, "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["document"]["document_id"]

        # 3. Create conversation & ask follow-up turns
        conv_id = client.post(
            "/api/v1/chat/conversations", json={"document_ids": [doc_id]}
        ).json()["conversation_id"]
        ask1 = client.post(
            "/api/v1/chat/ask",
            json={"question": "What is the termination notice?", "conversation_id": conv_id},
        )
        assert ask1.status_code == 200
        assert "30 days" in ask1.json()["answer"]

        # 4. Run full legal analysis (Phase 12 + Phase 13)
        run_resp = client.post(f"/api/v1/analysis/{doc_id}/run")
        assert run_resp.status_code == 200
        bundle = run_resp.json()
        assert len(bundle["clause_extraction"]["clauses"]) == 2
        assert bundle["risk_analysis"]["medium_risk_count"] == 1
        assert bundle["risk_analysis"]["low_risk_count"] == 1
        calls_after_run = mock_llm.call_count

        # 5. Cached GET & POST without force_refresh do not burn extra LLM calls
        get_resp = client.get(f"/api/v1/analysis/{doc_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["clause_extraction"]["document_id"] == doc_id
        assert client.post(f"/api/v1/analysis/{doc_id}/clauses").status_code == 200
        assert client.post(f"/api/v1/analysis/{doc_id}/risks").status_code == 200
        assert mock_llm.call_count == calls_after_run

        # 6. Cross-user isolation: Bob cannot access or analyze Alice's document
        current_user["id"] = "user_bob"
        assert client.get(f"/api/v1/analysis/{doc_id}").status_code == 404
        assert client.post(f"/api/v1/analysis/{doc_id}/run").status_code == 404

        # 7. Delete document removes stored analysis bundle cleanly
        current_user["id"] = "user_alice"
        assert client.delete(f"/api/v1/documents/{doc_id}").status_code == 200
        assert pipeline.analysis_store.get_bundle(doc_id, user_id="user_alice") is None
    pipeline.close()
