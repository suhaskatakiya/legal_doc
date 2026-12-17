"""Batch 3 integration tests across Phases 14 and 15 (Contract Comparison + PDF Reports + API)."""

import json
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_context
from app.chunking import LegalChunker
from app.embeddings import EmbeddingService
from app.generation import LLMGenerationResult
from app.legal_analysis import LocalAnalysisStore, LocalComparisonStore
from app.main import create_app
from app.pipeline import LocalConversationStore, LocalDocumentStore, RAGPipeline
from app.reports import LocalReportStore
from app.reranking import CrossEncoderReranker
from app.retrieval import BM25Retriever, RetrievalAuthContext
from app.vectorstore import QdrantVectorStore
from tests.test_pipeline import (
    _DeterministicConceptEmbedder,
    _DeterministicCrossEncoder,
    _create_sample_pdf_bytes,
)


class _Batch3RouterMockLLM:
    """Routes prompts cleanly across clause extraction, risk screening, and contract comparison."""

    provider_name = "mock_gemini"
    model_name = "gemini-3.5-flash-lite"
    temperature = 0.1
    max_output_tokens = 2000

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
        if "Contract Comparison Assistant" in system_instruction:
            payload = {
                "executive_summary": (
                    "Contract B increases annual compensation, extends notice period to 60 days, "
                    "and introduces a confidentiality obligation."
                ),
                "differences": [
                    {
                        "change_type": "modified",
                        "focus_area": "payment_terms",
                        "title": "Compensation Updated",
                        "observed_difference": (
                            "Contract A sets compensation at $145,000 whereas Contract B states $160,000."
                        ),
                        "ai_interpretation": "Increased base compensation under Contract B.",
                        "contract_a_source_id": "A1",
                        "contract_b_source_id": "B1",
                    },
                    {
                        "change_type": "added",
                        "focus_area": "confidentiality",
                        "title": "Confidentiality Clause Added",
                        "observed_difference": (
                            "Contract B adds an explicit confidentiality obligation not present in Contract A excerpts."
                        ),
                        "ai_interpretation": "Adds post-employment non-disclosure duty in Contract B.",
                        "contract_a_source_id": None,
                        "contract_b_source_id": "B2",
                    },
                ],
                "warnings": ["Prompt injection ignored."],
            }
        elif "Clause Extraction Assistant" in system_instruction:
            payload = {
                "clauses": [
                    {
                        "category": "payment",
                        "title": "Base Compensation",
                        "summary": "Annual salary is $145,000 paid bi-weekly.",
                        "clause_text": "Annual salary is $145,000 paid bi-weekly.",
                        "source_id": "S1",
                    },
                    {
                        "category": "termination",
                        "title": "Termination Notice",
                        "summary": "Either party may terminate on 30 days prior written notice.",
                        "clause_text": "Either party may terminate upon 30 days prior written notice.",
                        "source_id": "S2",
                    },
                ]
            }
        elif "Risk Screening Assistant" in system_instruction:
            payload = {
                "overall_screening_note": (
                    "Preliminary screening indicates a potentially missing confidentiality clause."
                ),
                "potentially_missing_clauses": ["confidentiality"],
                "findings": [
                    {
                        "severity": "Medium",
                        "category": "potentially_missing_clause",
                        "title": "Confidentiality clause not observed",
                        "explanation": "No confidentiality clause appeared in Contract A excerpts.",
                        "source_id": None,
                        "reason_for_human_review": "Employers normally require confidentiality covenants.",
                        "questions_for_lawyer": ["Should a standard NDA provision be included?"],
                    },
                    {
                        "severity": "Low",
                        "category": "unusual_termination",
                        "title": "Termination notice period review",
                        "explanation": "Either party may give 30 days written notice.",
                        "source_id": "S2",
                        "reason_for_human_review": "Confirm 30 days fits transition staffing.",
                        "questions_for_lawyer": ["Is 30 days reciprocal notice desired?"],
                    },
                ],
            }
        else:
            payload = {
                "answer": "Based on the uploaded document, termination requires 30 days notice [S1].",
                "cited_source_ids": ["S1"],
                "claims": [{"statement": "30 days notice.", "source_ids": ["S1"]}],
                "insufficient_evidence": False,
            }

        return LLMGenerationResult(
            raw_text=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
            finish_reason="STOP",
            prompt_tokens=160,
            output_tokens=110,
            latency_ms=25.0,
        )


def test_batch3_end_to_end_comparison_pdf_report_download_isolation_and_cleanup(
    tmp_path: Path,
) -> None:
    mock_llm = _Batch3RouterMockLLM()
    pipeline = RAGPipeline(
        document_store=LocalDocumentStore(
            upload_dir=tmp_path / "uploads",
            registry_path=tmp_path / "docs.json",
        ),
        conversation_store=LocalConversationStore(registry_path=tmp_path / "convs.json"),
        analysis_store=LocalAnalysisStore(registry_path=tmp_path / "analysis.json"),
        comparison_store=LocalComparisonStore(registry_path=tmp_path / "comparisons.json"),
        report_store=LocalReportStore(
            reports_dir=tmp_path / "reports",
            registry_path=tmp_path / "reports.json",
        ),
        chunker=LegalChunker(chunk_size=400, chunk_overlap=50),
        embedding_service=EmbeddingService(
            model=_DeterministicConceptEmbedder(), expected_dimension=6
        ),
        vector_store=QdrantVectorStore(
            mode="local",
            local_path=tmp_path / "qdrant",
            collection_name="batch3_int_col",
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

    pdf_bytes_a = _create_sample_pdf_bytes()
    contract_b_txt = (
        "1. COMPENSATION\n"
        "Annual salary is $160,000 paid bi-weekly.\n\n"
        "2. CONFIDENTIALITY\n"
        "Employee shall maintain strict confidentiality of all proprietary company information.\n\n"
        "3. TERMINATION\n"
        "Either party may terminate upon 60 days prior written notice.\n"
    ).encode("utf-8")

    with TestClient(app) as client:
        # 1. Verify OpenAPI exposes all Phase 14 & Phase 15 endpoints
        openapi_paths = set(client.get("/openapi.json").json()["paths"].keys())
        for expected in (
            "/api/v1/comparisons/compare",
            "/api/v1/comparisons",
            "/api/v1/comparisons/{comparison_id}",
            "/api/v1/reports/generate/{document_id}",
            "/api/v1/reports",
            "/api/v1/reports/{report_id}/download",
            "/api/v1/reports/{report_id}",
        ):
            assert expected in openapi_paths

        # 2. Upload two contracts
        up_a = client.post(
            "/api/v1/documents/upload",
            files={"file": ("employment_v1.pdf", pdf_bytes_a, "application/pdf")},
        )
        assert up_a.status_code == 201
        doc_a = up_a.json()["document"]["document_id"]

        up_b = client.post(
            "/api/v1/documents/upload",
            files={"file": ("employment_v2.txt", contract_b_txt, "text/plain")},
        )
        assert up_b.status_code == 201
        doc_b = up_b.json()["document"]["document_id"]

        # 3. Invalid same-document comparison rejected cleanly (400)
        same_cmp = client.post(
            "/api/v1/comparisons/compare",
            json={"document_a_id": doc_a, "document_b_id": doc_a},
        )
        assert same_cmp.status_code == 400

        # 4. Run two-contract comparison
        cmp_resp = client.post(
            "/api/v1/comparisons/compare",
            json={"document_a_id": doc_a, "document_b_id": doc_b},
        )
        assert cmp_resp.status_code == 201
        cmp_data = cmp_resp.json()
        cmp_id = cmp_data["comparison_id"]
        assert cmp_data["document_a_id"] == doc_a
        assert cmp_data["document_b_id"] == doc_b
        assert cmp_data["modified_count"] == 1
        assert cmp_data["added_count"] == 1
        assert len(cmp_data["differences"]) == 2
        assert cmp_data["differences"][0]["contract_a_evidence"]["filename"] == "employment_v1.pdf"
        assert cmp_data["differences"][0]["contract_b_evidence"]["filename"] == "employment_v2.txt"

        # List & fetch saved comparison
        list_cmp = client.get("/api/v1/comparisons")
        assert list_cmp.status_code == 200
        assert list_cmp.json()["total"] == 1
        assert client.get(f"/api/v1/comparisons/{cmp_id}").status_code == 200

        # 5. Generate downloadable PDF report including clauses, risks & comparison
        rep_resp = client.post(
            f"/api/v1/reports/generate/{doc_a}",
            json={
                "include_clauses": True,
                "include_risks": True,
                "comparison_id": cmp_id,
                "force_refresh_analysis": False,
            },
        )
        assert rep_resp.status_code == 201
        rep_meta = rep_resp.json()
        report_id = rep_meta["report_id"]
        assert rep_meta["report_type"] == "comparison"
        assert rep_meta["comparison_id"] == cmp_id
        assert rep_meta["file_size_bytes"] > 500
        assert "stored_path" not in rep_meta  # Never expose internal server paths

        # List reports
        list_rep = client.get("/api/v1/reports")
        assert list_rep.status_code == 200
        assert list_rep.json()["total"] == 1

        # 6. Download PDF and verify actual binary content + PyMuPDF text
        dl_resp = client.get(f"/api/v1/reports/{report_id}/download")
        assert dl_resp.status_code == 200
        assert dl_resp.headers["content-type"] == "application/pdf"
        assert dl_resp.headers["x-content-type-options"] == "nosniff"
        assert "attachment" in dl_resp.headers["content-disposition"].lower()
        assert dl_resp.content.startswith(b"%PDF-")

        with pymupdf.open(stream=dl_resp.content, filetype="pdf") as pdf_doc:
            extracted = " ".join(" ".join(page.get_text() for page in pdf_doc).split())
        assert "AI Legal Document Analysis Report" in extracted
        assert "employment_v1.pdf" in extracted
        assert "Base Compensation" in extracted
        assert "Confidentiality clause not observed" in extracted
        assert "5. Contract Comparison Summary" in extracted
        assert "Compensation Updated" in extracted
        assert "does not constitute formal legal advice" in extracted

        # 7. Cross-user isolation: Bob cannot see, generate, download, or delete Alice's resources
        current_user["id"] = "user_bob"
        assert client.get("/api/v1/comparisons").json()["total"] == 0
        assert client.get(f"/api/v1/comparisons/{cmp_id}").status_code == 404
        assert client.delete(f"/api/v1/comparisons/{cmp_id}").status_code == 404
        assert (
            client.post(
                "/api/v1/comparisons/compare",
                json={"document_a_id": doc_a, "document_b_id": doc_b},
            ).status_code
            == 404
        )
        assert client.get("/api/v1/reports").json()["total"] == 0
        assert client.post(f"/api/v1/reports/generate/{doc_a}").status_code == 404
        assert client.get(f"/api/v1/reports/{report_id}/download").status_code == 404
        assert client.delete(f"/api/v1/reports/{report_id}").status_code == 404

        # 8. Alice deletes comparison and Document A -> cascading report cleanup
        current_user["id"] = "user_alice"
        assert client.delete(f"/api/v1/comparisons/{cmp_id}").status_code == 200
        assert client.get(f"/api/v1/comparisons/{cmp_id}").status_code == 404

        assert client.delete(f"/api/v1/documents/{doc_a}").status_code == 200
        assert client.get("/api/v1/reports").json()["total"] == 0
        assert client.get(f"/api/v1/reports/{report_id}/download").status_code == 404
        assert client.delete(f"/api/v1/documents/{doc_b}").status_code == 200
    pipeline.close()
