"""Gemini API integration and grounded legal answer generation package."""

from app.generation.citations import (
    CitationValidationResult,
    parse_structured_llm_output,
    validate_and_build_citations,
)
from app.generation.client import (
    BaseLLMClient,
    GeminiClient,
    clear_gemini_client_cache,
    get_genai_client,
)
from app.generation.exceptions import (
    GenerationError,
    GroundedResponseError,
    InvalidGenerationInputError,
    LLMAuthenticationError,
    LLMProviderError,
    LLMQuotaExceededError,
    LLMRateLimitError,
    LLMTimeoutError,
    MissingAPIKeyError,
)
from app.generation.models import (
    DEFAULT_LEGAL_DISCLAIMER,
    Citation,
    GeneratedAnswerResponse,
    LLMGenerationResult,
    ModelMetadata,
    SupportingEvidenceItem,
)
from app.generation.prompts import (
    SYSTEM_INSTRUCTION,
    BuiltPromptContext,
    build_grounded_context,
    sanitize_untrusted_delimiters,
)
from app.generation.service import GenerationService

__all__ = [
    "BaseLLMClient",
    "BuiltPromptContext",
    "Citation",
    "CitationValidationResult",
    "DEFAULT_LEGAL_DISCLAIMER",
    "GeminiClient",
    "GeneratedAnswerResponse",
    "GenerationError",
    "GenerationService",
    "GroundedResponseError",
    "InvalidGenerationInputError",
    "LLMAuthenticationError",
    "LLMGenerationResult",
    "LLMProviderError",
    "LLMQuotaExceededError",
    "LLMRateLimitError",
    "LLMTimeoutError",
    "MissingAPIKeyError",
    "ModelMetadata",
    "SYSTEM_INSTRUCTION",
    "SupportingEvidenceItem",
    "build_grounded_context",
    "clear_gemini_client_cache",
    "get_genai_client",
    "parse_structured_llm_output",
    "sanitize_untrusted_delimiters",
    "validate_and_build_citations",
]
