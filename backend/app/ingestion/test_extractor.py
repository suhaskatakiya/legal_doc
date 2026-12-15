
from app.ingestion.extractor import extract_text_from_pdf

pdf_path = r"C:\visual studio programs\rAG_project\legal_doc\sample_documents\employment.pdf"

pages = extract_text_from_pdf(pdf_path)

for page in pages:
    print(f"\n--- Page {page['page_number']} ---")
    print(page["text"])
