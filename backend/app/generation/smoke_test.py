"""Optional manual smoke test calling the live Gemini API using GEMINI_API_KEY from .env."""

from app.config import settings
from app.generation import GenerationService
from app.retrieval.models import RetrievedChunk


def main() -> None:
    if not settings.GEMINI_API_KEY:
        print("GEMINI_API_KEY is not set. Add it to .env before running this manual smoke test.")
        return

    sample_chunk = RetrievedChunk(
        point_id="smoke_pt_1",
        chunk_id="smoke_chunk_1",
        document_id="smoke_doc_1",
        user_id="smoke_user",
        text="4. TERMINATION: Either party may terminate this Agreement upon thirty (30) days prior written notice.",
        raw_text="4. TERMINATION: Either party may terminate this Agreement upon thirty (30) days prior written notice.",
        filename="employment.pdf",
        file_type="pdf",
        page_number=2,
        page_numbers=[2],
        page_locator="Page 2",
        paragraph_start=1,
        paragraph_end=1,
        section_heading="4. TERMINATION",
        clause_numbers=["4."],
        chunk_index=0,
        retrieval_method="hybrid",
        score=0.95,
        is_untrusted_evidence=True,
    )

    service = GenerationService()
    response = service.generate_answer(
        "How much written notice is required to terminate the agreement?",
        [sample_chunk],
    )
    print("Model:", response.model_info.model_name)
    print("Answer:", response.answer)
    print("Citations:", [c.model_dump() for c in response.citations])
    print("Insufficient Evidence:", response.insufficient_evidence)
    print("Warnings:", response.warnings)


if __name__ == "__main__":
    main()
