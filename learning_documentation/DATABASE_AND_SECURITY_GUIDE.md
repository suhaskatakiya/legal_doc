# Database & Security Guide

This guide covers all 10 relational database tables, repository design, Alembic migrations, JSON-to-SQL migration, and the multi-layered security controls built across Phases 1–20.

---

## 1. Relational Database Schema (SQLAlchemy 2.0 ORM)

Defined in [backend/app/database/orm_models.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/database/orm_models.py) using declarative base helpers (`JSONType`, `TZDateTime`) in [base.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/database/base.py).

```mermaid
erDiagram
    users ||--o{ documents : owns
    users ||--o{ processing_jobs : triggers
    users ||--o{ conversations : owns
    conversations ||--o{ messages : contains
    documents ||--o{ analysis_results : versioned_runs
    analysis_results ||--o{ extracted_clauses : clauses
    analysis_results ||--o{ risk_findings : findings
    documents ||--o{ contract_comparisons : compared_a_and_b
    documents ||--o{ reports : generates
    contract_comparisons ||--o{ reports : optional_link

    users {
        string user_id PK
        string email UK
        string password_hash
        boolean is_active
    }
    documents {
        string user_id PK, FK
        string document_id PK
        string filename
        string sha256
        int total_chunks
    }
    processing_jobs {
        string job_id PK
        string user_id FK
        string document_id
        string status
        int progress_percent
    }
    conversations {
        string conversation_id PK
        string user_id FK
        json document_ids
    }
    messages {
        string message_id PK
        string conversation_id FK
        string user_id FK
        int sequence_index
        string role
        json citations
    }
    analysis_results {
        string analysis_id PK
        string user_id FK
        string document_id FK
        int version
        boolean is_latest
    }
    extracted_clauses {
        string record_id PK
        string analysis_id FK
        string category
        string chunk_id
    }
    risk_findings {
        string record_id PK
        string analysis_id FK
        string severity
        string category
    }
    contract_comparisons {
        string comparison_id PK
        string user_id FK
        string document_a_id FK
        string document_b_id FK
        json differences
    }
    reports {
        string report_id PK
        string user_id FK
        string document_id FK
        string comparison_id FK
        string stored_path
    }
```

### Why Composite Keys & Foreign Keys Matter Here
Look closely at [orm_models.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/database/orm_models.py):
- **`documents` primary key is `(user_id, document_id)`:** Why? Two different users might upload the exact same public PDF template (`sha256[:16]` produces the same `document_id`), yet each user owns an isolated row and storage file!
- **Cross-User Foreign Key Prevention:** Child tables like `analysis_results`, `extracted_clauses`, `risk_findings`, `contract_comparisons`, and `reports` use **composite foreign keys** referencing `["documents.user_id", "documents.document_id"]` (and `messages` references `["conversations.user_id", "conversations.conversation_id"]`) with `ondelete="CASCADE"`. Even a bug in application code **cannot** link Alice's analysis, comparison, or report to Bob's document at the SQL database level!
- **Historical Analysis Preservation:** `analysis_results` has `UniqueConstraint("user_id", "document_id", "version")` and `is_latest` boolean so clicking **Re-run** stores a new version rather than overwriting prior runs, while `GET /{document_id}/history` retrieves all versions.

---

## 2. PostgreSQL vs. SQLite Differences & Dual Support

Configured in [backend/app/database/session.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/database/session.py) and `base.py`:
- **PostgreSQL (`postgresql+psycopg://...`):** Used in `docker-compose.yml` (`postgres:16-alpine`). Uses connection pooling (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`) and `JSONType` maps to PostgreSQL native **`JSONB`** (`sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), "postgresql")`).
- **SQLite (`sqlite:///...`):** Used in local dev & automated pytest suite. Enables foreign-key enforcement explicitly per connection (`PRAGMA foreign_keys=ON` inside `@event.listens_for(engine, "connect")`), uses `check_same_thread=False`, and maps `JSONType` to standard `JSON`.
- **Important Honesty Note:** While Alembic DDL compiles cleanly for PostgreSQL in `tests/test_database.py`, **live PostgreSQL server runtime has NOT yet been verified** because `psql` / PostgreSQL Server / Docker were not installed locally.

---

## 3. Alembic Migrations & JSON-to-SQL Migration

### Alembic ([alembic/versions/0001_initial_schema.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/alembic/versions/0001_initial_schema.py))
- `alembic upgrade head` creates all 10 tables, indexes, unique constraints, and foreign keys cleanly via SQLAlchemy ops (`render_as_batch=True` safe on SQLite).
- `alembic downgrade base` cleanly tears them down (`test_alembic_upgrade_downgrade_and_postgresql_ddl_compilation`).

### Idempotent JSON-to-SQL Migration ([database/migrate_json.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/database/migrate_json.py))
- `migrate_json_registries_to_sql(db)`:
  1. Reads Phase 10–15 `documents_registry.json`, `conversations_registry.json`, `analysis_registry.json`, `comparisons_registry.json`, and `reports_registry.json` in **read-only** mode (never deletes or alters JSON registries or disk PDF/upload files).
  2. Inserts users -> documents -> conversations & ordered messages -> historical analyses + clauses + risks -> comparisons -> reports in FK dependency order, skipping any already-present IDs (idempotent).
  3. Verifies database state vs expected keys and returns `JsonMigrationSummary(verified=True/False)`.

---

## 4. Security Architecture (Defense in Depth)

| Security Layer | Implementation in Codebase | File Reference |
|---|---|---|
| **Password Hashing** | `bcrypt` salted adaptive hashing (12 rounds default, 8+ chars, letters+digits, max 72 UTF-8 bytes) + timing-equal dummy check on unknown email login. | [app/auth/security.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/auth/security.py), [service.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/auth/service.py) |
| **JWT Lifecycle** | Signed `HS256`/`HS384`/`HS512` PyJWT with `sub`, `email`, `jti`, `iat`, `exp`, `token_type="access"`. Rejects `alg: none`, expired tokens, tampered signatures, or inactive users (`is_active=False`). | [app/auth/security.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/auth/security.py), [dependencies.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/api/dependencies.py) |
| **User Ownership Isolation** | Client-supplied `user_id` is never trusted. Every SQL repository, Qdrant vector filter (`_build_user_filter`), BM25 dict lookup, and Cross-Encoder `rerank()` requires server-verified `user_id`. | [retrieval/filters.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/retrieval/filters.py), [qdrant_store.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/vectorstore/qdrant_store.py), [database/stores.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/database/stores.py) |
| **File Security & Path Traversal** | 25 MB upload limit enforced incrementally (`await file.read(max_bytes + 1)`), binary magic-byte validation (`%PDF-`, DOCX XML ZIP), `sanitize_filename()`, `safe_join_directory()`, `validate_path_within()`, `X-Content-Type-Options: nosniff`. | [ingestion/validator.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/ingestion/validator.py), [security/guards.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/security/guards.py) |
| **Rate Limiting (`slowapi`)** | IP-keyed rate limits (`200/minute` default, `20/minute` auth, `30/minute` upload, `60/minute` AI endpoints) returning `429` + `Retry-After: 60`. | [security/rate_limit.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/security/rate_limit.py), [api/errors.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/api/errors.py) |
| **Prompt Injection Defense** | Structural separation of `SYSTEM_INSTRUCTION`, `<user_question>`, and `<untrusted_evidence_sources>`; XML delimiter escaping (`sanitize_untrusted_delimiters`); injection pattern telemetry (`detect_prompt_injection_signals`); system prompt leak check; output secret redaction. | [generation/prompts.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/generation/prompts.py), [generation/service.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/generation/service.py) |
| **Secret & Log Safety** | `SecretMaskingFilter` masks `AIza...`, `Bearer ...`, `api_key=...`, `password=...` across loggers, ReportLab PDFs (`_safe_xml`), and HTTP error responses (`_safe_user_detail`). API keys never leave backend `.env`. | [security/guards.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/security/guards.py), [api/errors.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/api/errors.py) |
| **HTTP Security Headers & Production Fail-Closed** | Middleware sets `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/v1/auth/*`, CSP, and HSTS (in `production`). `Settings.validate_runtime_security()` aborts startup if production config is unsafe. | [main.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/main.py), [config.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/config.py) |

### Note on Frontend Token Storage (`sessionStorage` Trade-off)
- Currently, the React client stores the short-lived bearer JWT in `window.sessionStorage` ([frontend/src/services/api.js](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/services/api.js)), which clears when the tab closes and keeps our decoupled Vite proxy/CORS setup simple.
- **Security limitation:** Any JavaScript running on the page (if an XSS vulnerability existed) can read `sessionStorage`. We mitigate XSS by avoiding `dangerouslySetInnerHTML`, escaping ReportLab XML, and enforcing strict Nginx/backend CSP headers (`script-src 'self'`). Before public production launch, migrating auth tokens to `HttpOnly; Secure; SameSite=Lax` cookies is documented in [docs/SECURITY.md](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/docs/SECURITY.md).
