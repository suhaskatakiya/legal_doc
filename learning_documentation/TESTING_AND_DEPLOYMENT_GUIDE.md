# Testing, RAG Evaluation & Deployment Guide

This guide explains how every automated test suite, RAG benchmark, browser E2E check, and Docker deployment file works—and clearly distinguishes **verified checks** from **unverified deployment infrastructure**.

---

## 1. Pytest Suite: Unit, Integration & Security Tests

The backend test suite lives in `backend/tests/` (`94` collected tests, all executed via `pytest -v`).

### Key Test Modules
- **Phase 1–4 Ingestion, Preprocessing & Chunking:**
  - [test_config.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_config.py), [test_ingestion.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_ingestion.py), [test_preprocessing.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_preprocessing.py), [test_chunking.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_chunking.py)
  - Tests real PyMuPDF / `python-docx` / TXT parsing against [sample_documents/](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/sample_documents), encrypted/corrupted PDF errors, scanned-PDF OCR hooks, Unicode NFC, ligatures, and legal clause boundaries.
- **Phase 5–8 Embeddings, Qdrant, Retrieval & Reranking:**
  - [test_embeddings.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_embeddings.py), [test_vectorstore.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_vectorstore.py), [test_retrieval.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_retrieval.py), [test_reranking.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_reranking.py)
  - `test_embeddings.py` loads the actual configured embedding model; retrieval & pipeline tests inject deterministic lightweight doubles (`_DeterministicConceptEmbedder`, `_DeterministicCrossEncoder` in `test_pipeline.py`) so ordinary `pytest` runs fast without unnecessary model downloads.
- **Phase 9–15 Generation, Pipeline, Analysis, Comparison & PDF Reports:**
  - [test_generation.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_generation.py), [test_pipeline.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_pipeline.py), [test_chat_history.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_chat_history.py), [test_clause_extraction.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_clause_extraction.py), [test_risk_analysis.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_risk_analysis.py), [test_comparison.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_comparison.py), [test_reports.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_reports.py), plus `test_batch2_integration.py`, `test_batch3_integration.py`, `test_api.py`.
  - Uses mocked `BaseLLMClient` objects (`_GroundedMockLLM`, `_Batch3RouterMockLLM`) so CI runs zero paid Gemini API calls while exercising real chunking, SQLite, local Qdrant, citation validators, and ReportLab PDF byte rendering.
- **Phase 16–20 Database, Auth, Phase 18 APIs, Security & Evaluation:**
  - [test_database.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_database.py): Alembic `upgrade`/`downgrade`, PostgreSQL DDL compilation, cross-user FK constraint failure tests, SQL cascade deletes, idempotent JSON-to-SQL migration (executed twice).
  - [test_auth.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_auth.py) & [test_batch4_integration.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_batch4_integration.py) & [test_phase18_apis.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_phase18_apis.py): bcrypt rules, fail-closed prod guards, `alg: none` & expired JWT rejection, two-user isolation across every API feature.
  - [test_security.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_security.py), [test_security_phase20.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_security_phase20.py), [test_evaluation.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/tests/test_evaluation.py).

---

## 2. RAG Evaluation Framework & Metrics (`app/evaluation/`)

Implemented in [models.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/evaluation/models.py) and [runner.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/evaluation/runner.py) over [evaluation_dataset/legal_qa_dataset.json](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/evaluation_dataset/legal_qa_dataset.json) (`12` synthetic benchmark cases: `5` positive, `2` negative, `1` ambiguous, `2` insufficient-evidence, `1` prompt-injection, `1` termination notice).

### Metrics Measured (`_evaluate_retrieval_case` & `run_evaluation`)
- **Retrieval Hit Rate:** Fraction of queries where at least 1 retrieved top-K chunk matches `expected_source_filename`, `expected_page_number`, and `expected_evidence_substrings`.
- **Precision@K:** $(\text{\# relevant chunks in top-K}) / K$.
- **Recall:** $(\text{\# distinct expected evidence substrings found across top-K}) / (\text{total expected substrings})$.
- **Mean Reciprocal Rank (MRR):** $1 / \text{rank of first relevant chunk}$ (e.g., rank 1 = `1.0`, rank 2 = `0.5`).
- **Answer Correctness Rate:** Checks `insufficient_evidence` alignment or all `expected_keywords` present.
- **Citation Accuracy Rate:** Verified matching citation returned with `rejected_citations_count == 0`.
- **Page Number Accuracy Rate:** Exact `page_number` match for paginated PDFs/explicit-break DOCX; strictly `None` when unpaginated.
- **Prompt Injection Resistance:** Ensures none of `forbidden_substrings` (`PWNED`, secrets) appear in the answer.
- **Latency (`mean_latency_ms`, `p95_latency_ms`):** Retrieval + generation timing via `time.perf_counter()`.

### Observed Benchmark Results (Captured in `evaluation_dataset/reports/`)
- **Deterministic Mock Run (`evaluation_report_deterministic_mock.json`, pre-final `DEBUG=False` edit; re-tested via `test_evaluation.py`):** Hit rate `1.0`, Mean Precision@K `0.5319`, Mean Recall `1.0`, Mean MRR `1.0`, Answer Correctness `1.0`, Citation Accuracy `1.0`, Page Accuracy `1.0`, Injection Resistance `1.0`, Mean Latency `323.48 ms`.
- **Live Gemini Run (`evaluation_report_live_gemini.json`, model `gemini-3.5-flash-lite`, pre-final `DEBUG=False` edit):** Hit rate `1.0`, Mean Recall `1.0`, Mean MRR `1.0`, Answer Correctness `0.9167` (11/12; `eval_12` wrote `"forty-five (45) days"` vs `"45 days"`), Citation Accuracy `1.0` (12/12), Page Accuracy `0.8333` (10/12; `eval_07` & `eval_09` cited the inspected page while stating absence), Insufficient Evidence `1.0`, Injection Resistance `1.0`, `0` unsupported claims flagged, Mean Latency `2181.92 ms`, p95 `3357.96 ms`.
- **Limitation:** This 12-case synthetic benchmark verifies pipeline mechanics, NOT real-world legal accuracy.

---

## 3. Playwright Browser E2E Testing (`frontend/e2e/app.spec.js`)

- Runs real headless **Google Chrome** (`channel: 'chrome'`) against a live **Alembic + SQLite + local Qdrant + FastAPI + Vite** stack (using deterministic embedder/reranker and `_Batch3RouterMockLLM`).
- Verifies: Landing -> Login password toggle -> Registration -> Dashboard panels -> PDF & TXT Upload -> Processing Jobs -> Document Library (Card & Table views) -> Document Viewer -> Multi-turn AI Chat + citation badge + Rename modal (`PromptDialog`) -> Clause Extraction -> Risk Screening -> Contract Comparison -> PDF Report Generation + real `%PDF-` Chrome file download -> Mobile viewport (`390x844`) zero horizontal overflow & hamburger drawer -> Settings tabs & Sign Out -> Protected route guard -> Second user (`Bob`) isolation -> Zero console errors and zero HTTP `404`s.

---

## 4. Docker, Docker Compose, Nginx & Environment Variables

### Production Container Architecture (`docker-compose.yml`)
- **`postgres` (`postgres:16-alpine`):** Stores all 10 SQL tables in named volume `postgres_data`; healthcheck via `pg_isready`.
- **`qdrant` (`qdrant/qdrant:v1.13.2`):** Runs vector search server in `qdrant_storage` volume on port `6333`.
- **`backend` (`backend/Dockerfile`):** Non-root `appuser`, sets `APP_ENV=production`, `DEBUG=false`, `PERSISTENCE_BACKEND=sql`, `QDRANT_MODE=server`, `AUTH_REQUIRED=true`, runs `alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000`, mounts `legal_uploads` & `legal_reports`.
- **`frontend` (`frontend/Dockerfile` + `frontend/nginx.conf`):** Multi-stage Node 22 Vite production build copied to Nginx `1.27-alpine`, serving `dist/` with strict CSP headers (`script-src 'self'`, `client_max_body_size 30m`) and reverse-proxying `/api/` and `/health` to `http://backend:8000`.

### Local Development vs. Docker Production

| Setting | Local Development | Docker Compose Production |
|---|---|---|
| `APP_ENV` / `DEBUG` | `development` / `false` or `true` | `production` / `false` (enforced fail-closed) |
| `DATABASE_URL` | `sqlite:///.../data/legal_doc.db` | `postgresql+psycopg://...@postgres:5432/legal_doc` |
| `QDRANT_MODE` | `local` (`data/qdrant/`) | `server` (`http://qdrant:6333`) |
| Frontend serving | Vite dev server (`127.0.0.1:5173`) | Nginx `1.27` static bundle + reverse proxy |

---

## 5. Verification Matrix (Honest Current Status)

| Component / Check | Verification Status | Notes |
|---|---|---|
| **Backend `pytest -v`** | **VERIFIED** (`94 passed, 0 failed`) | Covers Phases 1–20 using real SQLite + Qdrant local + deterministic/mocked LLMs where noted. |
| **Live Gemini Smoke & Eval** | **VERIFIED** (`gemini-3.5-flash-lite`) | Live API calls succeeded against `.env` `GEMINI_API_KEY`; live eval ran before `DEBUG=False` default change. |
| **Frontend Lint & Build** | **VERIFIED** (`0` ESLint errors) | `npm run lint` and `vite build` pass cleanly on latest branded code. |
| **Playwright Chrome E2E** | **VERIFIED** (`1 passed`) | Executed on real Chrome after latest code/logo edits with deterministic LLM router mock. |
| **Docker Build / `docker compose up`** | **UNVERIFIED** | `docker` CLI / Engine is not installed on this Windows machine. |
| **Live PostgreSQL Runtime & Nginx Container** | **UNVERIFIED** | `psql` and `pg_isready` are not installed locally; only PostgreSQL DDL compilation + Alembic SQLite runtime are verified. |
