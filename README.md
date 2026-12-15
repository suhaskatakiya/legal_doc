# AI Legal Document Analyzer

An end-to-end Retrieval-Augmented Generation (RAG) web application for uploading, analyzing, and comparing legal documents with verifiable citations.

## Current Progress

- **Phase 1 — Foundation & Configuration:** Completed (`backend/app/config.py`, `.env.example`, `.gitignore`, `backend/requirements.txt`, modular package layout).
- **Phase 2 — Document Ingestion:** Completed (`backend/app/ingestion/`): PDF (`pymupdf`), DOCX (`python-docx`), TXT extraction, file/signature validation, metadata preservation, multi-document batch ingestion, scanned-PDF detection, and `OCRProvider` extension hook.
- **Phase 3 — Text Preprocessing:** Completed (`backend/app/preprocessing/`): Unicode normalization, whitespace cleanup, paragraph and heading/clause structure preservation, optional boilerplate header/footer removal, and raw-text preservation for source evidence.
- **Phase 4 — Legal-Aware Chunking:** Completed (`backend/app/chunking/`): Configurable chunk size (default `1000`) and overlap (default `200`), legal clause/section preservation, safe long-clause splitting, non-invented DOCX locators (paragraph/section references unless explicit page breaks exist), and full chunk metadata (`document_id`, `filename`, `chunk_id`, `page_number`, `page_locator`, `section_heading`, `chunk_index`).

## Running Backend & Tests (PowerShell)

```powershell
# Run full test suite (Phases 1-4)
Set-Location "c:\visual studio programs\rAG_project\legal_doc\backend"
& "c:\visual studio programs\.venv\Scripts\pytest.exe" -v

# Run ingestion smoke test
Set-Location "c:\visual studio programs\rAG_project\legal_doc\backend"
& "c:\visual studio programs\.venv\Scripts\python.exe" -m app.ingestion.test_extractor

# Start FastAPI server (Swagger at http://127.0.0.1:8000/docs)
Set-Location "c:\visual studio programs\rAG_project\legal_doc\backend"
& "c:\visual studio programs\.venv\Scripts\uvicorn.exe" app.main:app --reload
```
