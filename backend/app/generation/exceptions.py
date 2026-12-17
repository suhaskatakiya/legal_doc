"""Custom exceptions for Gemini API integration and grounded generation."""


class GenerationError(Exception):
    """Base user-safe exception for LLM generation errors (never exposes API keys or prompts)."""


class MissingAPIKeyError(GenerationError):
    """Raised when GEMINI_API_KEY is missing from backend configuration."""


class LLMAuthenticationError(GenerationError):
    """Raised when Gemini API authentication or permission fails."""


class LLMRateLimitError(GenerationError):
    """Raised when Gemini API rate limits (429) persist after configured retries."""


class LLMQuotaExceededError(GenerationError):
    """Raised when Gemini API quota or billing limits are exhausted."""


class LLMTimeoutError(GenerationError):
    """Raised when Gemini API calls exceed the configured timeout."""


class LLMProviderError(GenerationError):
    """Raised when the underlying LLM provider returns an unexpected error."""


class InvalidGenerationInputError(GenerationError):
    """Raised when user question or supplied evidence inputs are invalid."""


class GroundedResponseError(GenerationError):
    """Raised when a model response cannot be parsed or grounded safely."""
