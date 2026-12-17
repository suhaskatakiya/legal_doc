"""Modular LLM provider interface and Google Gemini API client with retry & error handling."""

import hashlib
import logging
import threading
import time
from typing import Any, Callable, Protocol, runtime_checkable

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.config import settings
from app.generation.exceptions import (
    LLMAuthenticationError,
    LLMProviderError,
    LLMQuotaExceededError,
    LLMRateLimitError,
    LLMTimeoutError,
    MissingAPIKeyError,
)
from app.generation.models import LLMGenerationResult
from app.security.guards import SecretMaskingFilter, redact_secrets

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())

_GEMINI_CLIENT_CACHE: dict[tuple[str, int], genai.Client] = {}
_GEMINI_CLIENT_LOCK = threading.Lock()


@runtime_checkable
class BaseLLMClient(Protocol):
    """Provider-agnostic LLM client interface so Gemini can be swapped or extended cleanly."""

    provider_name: str
    model_name: str
    temperature: float
    max_output_tokens: int

    def generate(
        self,
        system_instruction: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
        response_mime_type: str | None = None,
    ) -> LLMGenerationResult: ...


def _hash_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


def get_genai_client(api_key: str, *, timeout_seconds: float) -> genai.Client:
    """Create or reuse a cached google.genai.Client for the given key hash and timeout."""
    timeout_ms = max(1, int(timeout_seconds * 1000))
    cache_key = (_hash_key(api_key), timeout_ms)
    with _GEMINI_CLIENT_LOCK:
        cached = _GEMINI_CLIENT_CACHE.get(cache_key)
        if cached is not None:
            return cached
        client = genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=timeout_ms),
        )
        _GEMINI_CLIENT_CACHE[cache_key] = client
        return client


def clear_gemini_client_cache() -> None:
    """Clear cached Gemini SDK clients (mainly for tests)."""
    with _GEMINI_CLIENT_LOCK:
        _GEMINI_CLIENT_CACHE.clear()


def _classify_provider_error(exc: Exception) -> tuple[type[Exception], bool, str]:
    """
    Map raw SDK/network exceptions to safe user-facing generation exceptions.

    Returns (ExceptionClass, is_retryable, safe_message).
    """
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    raw_msg = redact_secrets(str(exc)).lower()

    if isinstance(exc, TimeoutError) or "timeout" in raw_msg or "timed out" in raw_msg or "deadline" in raw_msg:
        return LLMTimeoutError, True, "Gemini API request timed out."

    if status_code in (401, 403) or any(
        tok in raw_msg for tok in ("api_key_invalid", "invalid api key", "unauthorized", "permission denied", "unauthenticated")
    ):
        return LLMAuthenticationError, False, "Gemini API authentication failed. Verify GEMINI_API_KEY."

    if "quota" in raw_msg or "billing" in raw_msg:
        return LLMQuotaExceededError, False, "Gemini API quota or billing limit exceeded."

    if status_code == 429 or "rate limit" in raw_msg or "resource_exhausted" in raw_msg or "too many requests" in raw_msg:
        return LLMRateLimitError, True, "Gemini API rate limit reached. Please retry shortly."

    if status_code in (500, 502, 503, 504) or "unavailable" in raw_msg or "service" in raw_msg:
        return LLMProviderError, True, "Gemini service is temporarily unavailable."

    if isinstance(exc, genai_errors.APIError):
        return LLMProviderError, False, f"Gemini API returned an error (status={status_code or 'unknown'})."

    return LLMProviderError, False, "Unexpected error while communicating with the LLM provider."


class GeminiClient:
    """Google Gemini API client using google-genai SDK with caching, timeouts, and retries."""

    provider_name = "google_gemini"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_name: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        retry_backoff_seconds: float | None = None,
        sdk_client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model_name = model_name or settings.GEMINI_MODEL
        self.temperature = temperature if temperature is not None else settings.GEMINI_TEMPERATURE
        self.max_output_tokens = (
            max_output_tokens if max_output_tokens is not None else settings.GEMINI_MAX_OUTPUT_TOKENS
        )
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.GEMINI_TIMEOUT_SECONDS
        )
        self.max_retries = max_retries if max_retries is not None else settings.GEMINI_MAX_RETRIES
        self.retry_backoff_seconds = (
            retry_backoff_seconds
            if retry_backoff_seconds is not None
            else settings.GEMINI_RETRY_BACKOFF_SECONDS
        )
        self._injected_sdk_client = sdk_client
        self._sleep_fn = sleep_fn

        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than 0.")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0.")

    def _get_sdk_client(self, timeout_seconds: float) -> Any:
        if self._injected_sdk_client is not None:
            return self._injected_sdk_client
        if not self._api_key or not self._api_key.strip():
            raise MissingAPIKeyError(
                "GEMINI_API_KEY is not configured. Set it in backend environment variables."
            )
        return get_genai_client(self._api_key.strip(), timeout_seconds=timeout_seconds)

    def generate(
        self,
        system_instruction: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
        response_mime_type: str | None = None,
    ) -> LLMGenerationResult:
        """Generate text from Gemini with configured retries, timeouts, and safe error mapping."""
        resolved_temp = temperature if temperature is not None else self.temperature
        resolved_max_tokens = (
            max_output_tokens if max_output_tokens is not None else self.max_output_tokens
        )
        resolved_timeout = (
            timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        )

        sdk_client = self._get_sdk_client(resolved_timeout)

        config_kwargs: dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": resolved_temp,
            "max_output_tokens": resolved_max_tokens,
        }
        if response_mime_type:
            config_kwargs["response_mime_type"] = response_mime_type

        config = genai_types.GenerateContentConfig(**config_kwargs)

        last_exc_cls: type[Exception] = LLMProviderError
        last_safe_msg = "Gemini generation failed."

        for attempt in range(self.max_retries + 1):
            start_time = time.perf_counter()
            try:
                response = sdk_client.models.generate_content(
                    model=self.model_name,
                    contents=user_prompt,
                    config=config,
                )
                latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
                raw_text = getattr(response, "text", None) or ""
                usage = getattr(response, "usage_metadata", None)
                prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
                output_tokens = getattr(usage, "candidates_token_count", None) if usage else None

                finish_reason = None
                candidates = getattr(response, "candidates", None) or []
                if candidates:
                    fr = getattr(candidates[0], "finish_reason", None)
                    finish_reason = str(fr) if fr is not None else None

                logger.debug(
                    "Gemini generation completed (model=%s, latency_ms=%.2f, attempt=%d)",
                    self.model_name,
                    latency_ms,
                    attempt + 1,
                )
                return LLMGenerationResult(
                    raw_text=raw_text,
                    provider=self.provider_name,
                    model_name=self.model_name,
                    finish_reason=finish_reason,
                    prompt_tokens=prompt_tokens,
                    output_tokens=output_tokens,
                    latency_ms=latency_ms,
                )
            except MissingAPIKeyError:
                raise
            except Exception as exc:
                exc_cls, is_retryable, safe_msg = _classify_provider_error(exc)
                last_exc_cls = exc_cls
                last_safe_msg = safe_msg
                logger.warning(
                    "Gemini generation error on attempt %d/%d (%s)",
                    attempt + 1,
                    self.max_retries + 1,
                    exc_cls.__name__,
                )
                if not is_retryable or attempt >= self.max_retries:
                    raise exc_cls(safe_msg) from exc

                delay = self.retry_backoff_seconds * (2**attempt)
                if delay > 0:
                    self._sleep_fn(delay)

        raise last_exc_cls(last_safe_msg)
