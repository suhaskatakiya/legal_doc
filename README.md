# AI Legal Document Analyzer

An end-to-end Retrieval-Augmented Generation (RAG) web application for uploading, analyzing, and comparing legal documents with verifiable citations.

## Current Progress (Phases 1–20 Complete)

- **Phases 1–4:** Config (`backend/app/config.py`), multi-format Ingestion (`pymupdf`, `python-docx`, TXT), Preprocessing, and Legal-Aware Chunking (`CHUNK_SIZE=1000`, `CHUNK_OVERLAP=200`).
- **Phases 5–6:** Cached `SentenceTransformer` Embeddings (`BAAI/bge-small-en-v1.5`, 384 dims) + persistent local Qdrant storage (`backend/app/vectorstore/`).
- **Phases 7–8:** Hybrid Retrieval (`SemanticRetriever` + `BM25Retriever` + Reciprocal Rank Fusion) + `CrossEncoderReranker` (`cross-encoder/ms-marco-MiniLM-L-6-v2`).
- **Phase 9:** Modular `GeminiClient` (`google-genai`, default `gemini-3.5-flash-lite`), structural prompt-injection isolation, and verified citations.
- **Phase 10:** End-to-end `RAGPipeline` (`backend/app/pipeline/`) + document, job-status, & Q&A endpoints (`/api/v1/documents/*`, `/api/v1/documents/jobs/*`, `/api/v1/chat/ask`).
- **Phase 11 — Document Chat & Conversation History:** Multi-turn follow-up contextualization and user-scoped conversation persistence (`/api/v1/chat/conversations/*`).
- **Phase 12 — Legal Clause Extraction:** Categorization across all 10 legal clause categories (`termination`, `payment`, `confidentiality`, `liability`, `indemnification`, `intellectual_property`, `dispute_resolution`, `governing_law`, `non_compete`, `non_disclosure`) with chunk-verified source citations (`/api/v1/analysis/{document_id}/clauses`).
- **Phase 13 — Legal Risk Screening:** `Low` / `Medium` / `High` screening with `reason_for_human_review`, `questions_for_lawyer`, potentially missing clause detection, verified excerpts, and non-legal-advice disclaimers (`/api/v1/analysis/{document_id}/risks`, `/run`, `GET /{document_id}`).
- **Phase 14 — Contract Comparison:** Side-by-side comparison of two uploaded contracts classifying `added`, `removed`, and `modified` clauses across key legal focus areas with verified provenance from both contracts (`/api/v1/comparisons/compare`, `/api/v1/comparisons`, `GET/DELETE /{comparison_id}`).
- **Phase 15 — PDF Report Generation:** Downloadable ReportLab PDF reports (`PDFReportGenerator`, `REPORTS_DIR`) combining document summary, extracted clauses, risk findings, missing provisions, supporting citations/locators, optional contract comparison summary, and legal disclaimers (`/api/v1/reports/generate/{document_id}`, `/api/v1/reports`, `/{report_id}/download`, `DELETE /{report_id}`).
- **Phase 16 — SQLAlchemy Database & Migrations:** 10 relational tables (`users`, `documents`, `processing_jobs`, `conversations`, `messages`, `analysis_results`, `extracted_clauses`, `risk_findings`, `contract_comparisons`, `reports`) under `backend/app/database/` with Alembic migrations (`backend/alembic/`), historical analysis versioning, SQL repositories behind Store Protocols, PostgreSQL (`psycopg[binary]`, `JSONB`) target support, local SQLite fallback, and idempotent JSON-to-SQL migration (`python -m app.database.migrate_json`).
- **Phase 17 — React Frontend (`frontend/`):** Complete React 19 + Vite + Tailwind CSS v4 + React Router + Axios SaaS interface covering Landing, Register, Login, Dashboard, Document Upload, Document Library, Document Viewer (PDF preview + chunk inspector), Processing Jobs, AI Chat, Legal Clause Analysis, Risk Analysis, Contract Comparison, PDF Reports, and Settings/Profile (`sessionStorage` JWT with automatic `401` expiry redirect).
- **Phase 18 — Complete REST APIs & Auth:** `bcrypt` password hashing, signed `PyJWT` (`HS256`/`HS384`/`HS512`) access tokens, `/api/v1/auth/*` (including `PATCH /me` and `POST /change-password`), `/api/v1/documents/{id}/chunks` & `/download`, `/api/v1/documents/jobs/*`, `PATCH /api/v1/chat/conversations/{id}`, `/api/v1/analysis/{id}/history` & `DELETE`, `/api/v1/comparisons/*`, and `/api/v1/reports/*` (including `GET /{report_id}`).
- **Phase 19 — Evaluation & Browser Testing (`evaluation_dataset/`, `backend/app/evaluation/`, `frontend/e2e/`):** Reproducible 12-case legal Q&A benchmark measuring retrieval hit rate, Precision@k, Recall, MRR, citation/source/page accuracy, insufficient-evidence refusal, prompt-injection resistance, and latency (`python -m app.evaluation.runner`), plus headless Chrome Playwright E2E browser tests (`npm run test:e2e`).
- **Phase 20 — Security Hardening & Docker (`backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`):** `slowapi` rate limiting (`RATE_LIMIT_*`), HTTP/Nginx security headers (`CSP`, `nosniff`, `DENY`/`SAMEORIGIN`, `no-store` on `/auth/*`), fail-closed production checks, and multi-service Compose stack (`postgres` + `qdrant` + `backend` + `frontend`).
- **Project-Wide Security:** `backend/app/security/` and [SECURITY.md](docs/SECURITY.md).

## Configuring Environment Variables

1. Obtain an API key from **Google AI Studio** (`https://aistudio.google.com/`) and set `GEMINI_API_KEY=...` in `backend/.env`.
2. Generate and set a strong `JWT_SECRET_KEY` (`>= 32` random characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`). Production fails closed if `JWT_SECRET_KEY` is weak/missing or `AUTH_REQUIRED=false`.
3. Database settings in `.env`: `PERSISTENCE_BACKEND=sql` and `DATABASE_URL=sqlite:///./backend/data/legal_doc.db` locally (or `postgresql+psycopg://postgres:postgres@localhost:5432/legal_doc` when a PostgreSQL server is running).

## Running Migrations, Backend & Tests (PowerShell)

```powershell
# 1. Apply Alembic database migrations
Set-Location "c:\visual studio programs\rAG_project\legal_doc\backend"
& "c:\visual studio programs\.venv\Scripts\alembic.exe" upgrade head

# 2. (Optional) Idempotently import existing Phase 10-15 JSON registries into SQL
& "c:\visual studio programs\.venv\Scripts\python.exe" -m app.database.migrate_json

# 3. Start the FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
& "c:\visual studio programs\.venv\Scripts\uvicorn.exe" app.main:app --reload

# 4. Start the React frontend (opens on http://127.0.0.1:5173 with Vite proxy to :8000)
Set-Location "c:\visual studio programs\rAG_project\legal_doc\frontend"
npm run dev

# 5. Build and lint frontend
npm run lint
npm run build

# 6. Run Phase 19 RAG Evaluation (deterministic offline benchmark; pass --live for Gemini)
Set-Location "c:\visual studio programs\rAG_project\legal_doc\backend"
& "c:\visual studio programs\.venv\Scripts\python.exe" -m app.evaluation.runner

# 7. Run the complete backend pytest suite (Phases 1-20 + Evaluation + Security)
& "c:\visual studio programs\.venv\Scripts\pytest.exe" -v
```

## Docker Deployment (PostgreSQL + Qdrant + Backend + Frontend)

```powershell
# Ensure root .env has POSTGRES_PASSWORD, JWT_SECRET_KEY (>=32 chars), GEMINI_API_KEY, and CORS_ORIGINS
Set-Location "c:\visual studio programs\rAG_project\legal_doc"
docker compose up --build -d
# Frontend: http://127.0.0.1:3000 | Backend Health: http://127.0.0.1:8000/health
```
