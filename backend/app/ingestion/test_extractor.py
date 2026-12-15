"""Manual smoke test for PDF, DOCX, and TXT document ingestion."""

from pathlib import Path

from app.config import PROJECT_ROOT
from app.ingestion.extractor import extract_text_from_pdf, ingest_document


def main() -> None:
    sample_dir = PROJECT_ROOT / "sample_documents"
    pdf_path = sample_dir / "employment.pdf"

    print(f"Running extract_text_from_pdf on: {pdf_path}")
    pages = extract_text_from_pdf(pdf_path)
    for page in pages:
        print(f"\n--- Page {page['page_number']} (chars={page['char_count']}) ---")
        print(page["text"])

    for filename in ("employment.pdf", "nda.docx", "service_agreement.txt"):
        file_path = Path(sample_dir) / filename
        if file_path.exists():
            result = ingest_document(file_path)
            print(
                f"\nIngested {result.metadata.filename}: "
                f"type={result.metadata.file_type}, "
                f"pages={result.metadata.total_pages}, "
                f"words={result.metadata.total_words}, "
                f"scanned={result.metadata.is_scanned_pdf}"
            )


if __name__ == "__main__":
    main()
