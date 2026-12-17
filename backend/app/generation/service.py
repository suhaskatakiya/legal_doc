"""Grounded answer generation service combining prompts, LLM client, and citation checks."""

import logging

from app.config import settings
from app.generation.citations import parse_structured_llm_output, validate_and_build_citations
from app.generation.client import BaseLLMClient, GeminiClient
from app.generation.exceptions import InvalidGenerationInputError
from app.generation.models import (
    DEFAULT_LEGAL_DISCLAIMER,
    GeneratedAnswerResponse,
    ModelMetadata,
)
from app.generation.prompts import build_grounded_context
from app.retrieval.models import RetrievedChunk
from app.security.guards import SecretMaskingFilter, redact_secrets

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())

_SYSTEM_LEAK_MARKERS = (
    "<untrusted_evidence_sources>",
    "</untrusted_evidence_sources>",
    "<user_question>",
    "</user_question>",
    "CORE PURPOSE & LEGAL SAFETY:",
    "PROMPT-INJECTION & UNTRUSTED DATA SECURITY:",
)


class GenerationService:
    """Generates grounded, citation-verified answers from retrieved legal evidence."""

    def __init__(self, llm_client: BaseLLMClient | None = None) -> None:
        self._llm_client = llm_client

    @property
    def llm_client(self) -> BaseLLMClient:
        if self._llm_client is None:
            self._llm_client = GeminiClient()
        return self._llm_client

    def generate_answer(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
        regenerate_on_unsupported: bool = True,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> GeneratedAnswerResponse:
        """
        Generate a grounded answer strictly from retrieved document chunks.

        Validates citations against supplied chunks, flags unsupported claims or
        hallucinated page numbers, protects against prompt injection, and returns
        a structured legal-safe response.
        """
        if not isinstance(question, str) or not question.strip():
            raise InvalidGenerationInputError("Question must be a non-empty string.")
        if not isinstance(chunks, list):
            raise InvalidGenerationInputError("chunks must be a list of RetrievedChunk objects.")
        for idx, chunk in enumerate(chunks):
            if not isinstance(chunk, RetrievedChunk):
                raise InvalidGenerationInputError(
                    f"Invalid chunk at index {idx}: expected RetrievedChunk."
                )

        resolved_temp = (
            temperature if temperature is not None else getattr(self._llm_client, "temperature", settings.GEMINI_TEMPERATURE)
        )
        resolved_max_tokens = (
            max_output_tokens
            if max_output_tokens is not None
            else getattr(self._llm_client, "max_output_tokens", settings.GEMINI_MAX_OUTPUT_TOKENS)
        )

        # Handle empty evidence safely without hallucinating or burning LLM quota
        if not chunks:
            model_name = (
                self._llm_client.model_name if self._llm_client is not None else settings.GEMINI_MODEL
            )
            provider = (
                self._llm_client.provider_name if self._llm_client is not None else "google_gemini"
            )
            return GeneratedAnswerResponse(
                answer=(
                    "The available document evidence is insufficient to answer your question because "
                    "no matching passages were retrieved from the selected documents. This does not "
                    "necessarily mean the provision is absent from the full document; please review the "
                    "source document directly or consult a qualified attorney."
                ),
                citations=[],
                supporting_evidence=[],
                insufficient_evidence=True,
                conflicting_evidence_detected=False,
                unsupported_claims_flagged=[],
                rejected_citation_ids=[],
                warnings=["No retrieved document evidence was provided for this question."],
                legal_disclaimer=DEFAULT_LEGAL_DISCLAIMER,
                model_info=ModelMetadata(
                    provider=provider,
                    model_name=model_name,
                    temperature=resolved_temp,
                    max_output_tokens=resolved_max_tokens,
                ),
            )

        ctx = build_grounded_context(
            question, chunks, conversation_history=conversation_history
        )
        llm_result = self.llm_client.generate(
            ctx.system_instruction,
            ctx.user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_seconds=timeout_seconds,
            response_mime_type="application/json",
        )

        parsed, parse_warnings = parse_structured_llm_output(llm_result.raw_text)
        validation = validate_and_build_citations(
            parsed, ctx.source_map, ctx.chunk_id_to_source_id
        )
        all_warnings = [*parse_warnings, *validation.warnings]

        # Attempt one strict regeneration if the model invented citations or left claims ungrounded
        if (
            regenerate_on_unsupported
            and not validation.insufficient_evidence
            and (validation.rejected_citation_ids or validation.unsupported_claims_flagged)
        ):
            logger.info("Detected invalid citations or unsupported claims; regenerating strictly grounded response.")
            correction_note = (
                "Your previous draft contained invalid citation IDs or unsupported statements. "
                "Regenerate using ONLY facts explicitly supported by valid source_ids in "
                "<untrusted_evidence_sources>. Remove unverified claims or set insufficient_evidence=true."
            )
            retry_ctx = build_grounded_context(
                question,
                chunks,
                strict_correction_note=correction_note,
                conversation_history=conversation_history,
            )
            llm_result = self.llm_client.generate(
                retry_ctx.system_instruction,
                retry_ctx.user_prompt,
                temperature=0.0,
                max_output_tokens=max_output_tokens,
                timeout_seconds=timeout_seconds,
                response_mime_type="application/json",
            )
            retry_parsed, retry_parse_warnings = parse_structured_llm_output(llm_result.raw_text)
            retry_validation = validate_and_build_citations(
                retry_parsed, retry_ctx.source_map, retry_ctx.chunk_id_to_source_id
            )
            validation = retry_validation
            all_warnings = [
                *retry_parse_warnings,
                *retry_validation.warnings,
                "Response was regenerated after citation verification flagged unsupported references.",
            ]

        if ctx.injection_signals_count > 0:
            all_warnings.append(
                "One or more retrieved document passages contained instruction-like text and were "
                "isolated strictly as untrusted evidence."
            )

        safe_answer = redact_secrets(validation.answer)
        if any(marker in safe_answer for marker in _SYSTEM_LEAK_MARKERS):
            safe_answer = (
                "Unable to display raw model output because internal prompt markers were detected. "
                "Please review the cited supporting evidence directly."
            )
            all_warnings.append("Output sanitized to prevent prompt structure leakage.")

        if validation.insufficient_evidence and "insufficient" not in safe_answer.lower():
            safe_answer = (
                f"{safe_answer}\n\nNote: Available document evidence is insufficient to provide a complete answer."
            ).strip()

        model_info = ModelMetadata(
            provider=llm_result.provider,
            model_name=llm_result.model_name,
            temperature=resolved_temp,
            max_output_tokens=resolved_max_tokens,
            finish_reason=llm_result.finish_reason,
            prompt_tokens=llm_result.prompt_tokens,
            output_tokens=llm_result.output_tokens,
            latency_ms=llm_result.latency_ms,
        )

        logger.debug(
            "Generated grounded response (citations=%d, insufficient=%s, warnings=%d)",
            len(validation.citations),
            validation.insufficient_evidence,
            len(all_warnings),
        )
        return GeneratedAnswerResponse(
            answer=safe_answer,
            citations=validation.citations,
            supporting_evidence=validation.supporting_evidence,
            insufficient_evidence=validation.insufficient_evidence,
            conflicting_evidence_detected=validation.conflicting_evidence_detected,
            unsupported_claims_flagged=validation.unsupported_claims_flagged,
            rejected_citation_ids=validation.rejected_citation_ids,
            warnings=list(dict.fromkeys(all_warnings)),
            legal_disclaimer=DEFAULT_LEGAL_DISCLAIMER,
            model_info=model_info,
        )
