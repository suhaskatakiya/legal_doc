"""Cross-Encoder reranking service powered by Sentence Transformers."""

import logging
import math
import threading
from typing import Any, Protocol, runtime_checkable

from sentence_transformers import CrossEncoder

from app.config import settings
from app.reranking.exceptions import (
    InvalidRerankerInputError,
    InvalidRerankScoreError,
    RerankerModelLoadError,
    RerankingError,
)
from app.retrieval.filters import resolve_authorized_user_id
from app.retrieval.models import RetrievalAuthContext, RetrievedChunk
from app.security.guards import SecretMaskingFilter

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())

_CROSS_ENCODER_CACHE: dict[tuple[str, str | None, int | None], CrossEncoder] = {}
_CROSS_ENCODER_LOCK = threading.Lock()


@runtime_checkable
class CrossEncoderModelProtocol(Protocol):
    """Protocol for CrossEncoder-compatible reranking models."""

    def predict(
        self,
        sentences: list[tuple[str, str]],
        *,
        batch_size: int = 16,
        show_progress_bar: bool = False,
    ) -> Any: ...


@runtime_checkable
class BaseReranker(Protocol):
    """Modular reranker interface allowing model/backend swaps."""

    enabled: bool

    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        *,
        top_n: int | None = None,
        authorized_user: RetrievalAuthContext | str | None = None,
    ) -> list[RetrievedChunk]: ...


def get_cross_encoder(
    model_name: str,
    *,
    device: str | None = None,
    max_length: int | None = None,
    local_files_only: bool | None = None,
) -> CrossEncoder:
    """Load and cache a Sentence Transformers CrossEncoder so it is reused across requests."""
    cache_key = (model_name, device, max_length)
    with _CROSS_ENCODER_LOCK:
        cached = _CROSS_ENCODER_CACHE.get(cache_key)
        if cached is not None:
            return cached
        try:
            logger.info(
                "Loading CrossEncoder reranker model '%s' (device=%s)",
                model_name,
                device or "auto",
            )
            kwargs: dict[str, Any] = {}
            if device is not None:
                kwargs["device"] = device
            if max_length is not None:
                kwargs["max_length"] = max_length

            if local_files_only is True:
                model = CrossEncoder(model_name, local_files_only=True, **kwargs)
            elif local_files_only is False:
                model = CrossEncoder(model_name, local_files_only=False, **kwargs)
            else:
                try:
                    model = CrossEncoder(model_name, local_files_only=True, **kwargs)
                except Exception:
                    model = CrossEncoder(model_name, **kwargs)
        except Exception as exc:
            logger.warning("CrossEncoder load failed for model '%s' (%s)", model_name, type(exc).__name__)
            raise RerankerModelLoadError(
                f"Unable to load reranking model '{model_name}'."
            ) from exc

        _CROSS_ENCODER_CACHE[cache_key] = model
        return model


def clear_reranker_model_cache() -> None:
    """Clear cached CrossEncoder models (mainly for test cleanup)."""
    with _CROSS_ENCODER_LOCK:
        _CROSS_ENCODER_CACHE.clear()


class CrossEncoderReranker:
    """Reranks retrieved untrusted legal chunks using a Sentence Transformers CrossEncoder."""

    def __init__(
        self,
        *,
        model_name: str | None = None,
        device: str | None = None,
        batch_size: int | None = None,
        max_length: int | None = None,
        enabled: bool | None = None,
        strict_scores: bool = True,
        model: CrossEncoderModelProtocol | None = None,
    ) -> None:
        self.model_name = model_name or settings.RERANKER_MODEL
        self.device = device if device is not None else settings.RERANKER_DEVICE
        self.batch_size = batch_size if batch_size is not None else settings.RERANKER_BATCH_SIZE
        self.max_length = max_length if max_length is not None else settings.RERANKER_MAX_LENGTH
        self.enabled = enabled if enabled is not None else settings.RERANKER_ENABLED
        self.strict_scores = strict_scores
        self._injected_model = model

        if self.batch_size <= 0:
            raise InvalidRerankerInputError("batch_size must be greater than 0.")
        if self.max_length <= 0:
            raise InvalidRerankerInputError("max_length must be greater than 0.")

    @property
    def model(self) -> CrossEncoderModelProtocol:
        """Return injected or cached CrossEncoder model."""
        if self._injected_model is not None:
            return self._injected_model
        return get_cross_encoder(
            self.model_name,
            device=self.device,
            max_length=self.max_length,
        )

    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        *,
        top_n: int | None = None,
        authorized_user: RetrievalAuthContext | str | None = None,
    ) -> list[RetrievedChunk]:
        """
        Score (query, chunk.text) pairs in batches, sort descending, preserve all metadata
        and prior retrieval scores, and enforce user-level isolation.
        """
        if not isinstance(query, str) or not query.strip():
            raise InvalidRerankerInputError("Query must be a non-empty string.")
        if not isinstance(chunks, list):
            raise InvalidRerankerInputError("chunks must be a list of RetrievedChunk objects.")
        if top_n is not None and top_n <= 0:
            raise InvalidRerankerInputError("top_n must be greater than 0.")

        expected_user_id: str | None = (
            resolve_authorized_user_id(authorized_user)
            if authorized_user is not None
            else None
        )

        if not chunks:
            return []

        for idx, chunk in enumerate(chunks):
            if not isinstance(chunk, RetrievedChunk):
                raise InvalidRerankerInputError(
                    f"Invalid chunk at index {idx}: expected RetrievedChunk."
                )
            if not isinstance(chunk.text, str) or not chunk.text.strip():
                raise InvalidRerankerInputError(
                    f"Chunk at index {idx} contains empty text and cannot be reranked."
                )
            if expected_user_id is not None and chunk.user_id != expected_user_id:
                from app.retrieval.exceptions import RetrievalAuthorizationError

                raise RetrievalAuthorizationError(
                    "Cross-user chunk detected during reranking; access denied."
                )

        resolved_top_n = top_n if top_n is not None else len(chunks)

        if not self.enabled:
            return [
                chunk.model_copy(update={"is_untrusted_evidence": True})
                for chunk in chunks[:resolved_top_n]
            ]

        clean_query = query.strip()
        # Treat chunk.text purely as untrusted data paired with query for scoring
        pairs: list[tuple[str, str]] = [(clean_query, chunk.text) for chunk in chunks]

        try:
            raw_scores = self._predict_in_batches(pairs)
        except RerankingError:
            raise
        except Exception as exc:
            logger.warning("CrossEncoder prediction failed (%s)", type(exc).__name__)
            raise RerankingError("Reranking inference failed.") from exc

        score_list = list(raw_scores)
        if len(score_list) != len(chunks):
            raise InvalidRerankScoreError(
                f"Score count mismatch: expected {len(chunks)}, received {len(score_list)}."
            )

        scored_items: list[tuple[bool, float, int, RetrievedChunk]] = []
        for idx, (chunk, raw_val) in enumerate(zip(chunks, score_list)):
            try:
                val = float(raw_val)
            except (TypeError, ValueError) as exc:
                if self.strict_scores:
                    raise InvalidRerankScoreError(
                        "Reranker produced a non-numeric score value."
                    ) from exc
                scored_items.append((False, float("-inf"), idx, chunk))
                continue

            if not math.isfinite(val):
                if self.strict_scores:
                    raise InvalidRerankScoreError(
                        "Reranker produced invalid non-finite score values (NaN or Inf)."
                    )
                scored_items.append((False, float("-inf"), idx, chunk))
                continue

            scored_items.append((True, val, idx, chunk))

        # Sort valid finite scores descending; tie-break by original RRF/retrieval order
        scored_items.sort(key=lambda item: (not item[0], -item[1] if item[0] else 0.0, item[2]))

        reranked: list[RetrievedChunk] = []
        for rank, (is_valid, val, _, chunk) in enumerate(scored_items[:resolved_top_n], start=1):
            rerank_val = val if is_valid else None
            reranked.append(
                chunk.model_copy(
                    update={
                        "rerank_score": rerank_val,
                        "rerank_rank": rank if is_valid else None,
                        "score": val if is_valid else chunk.score,
                        "is_untrusted_evidence": True,
                    }
                )
            )

        logger.debug(
            "Reranked %d candidate chunks down to %d results using model '%s'",
            len(chunks),
            len(reranked),
            self.model_name,
        )
        return reranked

    def _predict_in_batches(self, pairs: list[tuple[str, str]]) -> list[Any]:
        """Run model.predict respecting configured batch_size."""
        model = self.model
        if len(pairs) <= self.batch_size:
            return list(
                model.predict(
                    pairs,
                    batch_size=self.batch_size,
                    show_progress_bar=False,
                )
            )

        all_scores: list[Any] = []
        for start in range(0, len(pairs), self.batch_size):
            batch = pairs[start : start + self.batch_size]
            batch_scores = model.predict(
                batch,
                batch_size=self.batch_size,
                show_progress_bar=False,
            )
            all_scores.extend(list(batch_scores))
        return all_scores


def get_reranker(
    *,
    model_name: str | None = None,
    device: str | None = None,
    enabled: bool | None = None,
) -> CrossEncoderReranker:
    """Create a CrossEncoderReranker backed by the cached CrossEncoder model."""
    return CrossEncoderReranker(model_name=model_name, device=device, enabled=enabled)
