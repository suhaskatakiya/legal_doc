"""Qdrant vector store supporting local persistent storage and remote Qdrant servers."""

import logging
import math
import uuid
from pathlib import Path
from typing import Any, Literal

from qdrant_client import QdrantClient, models

from app.chunking.models import DocumentChunk
from app.config import settings
from app.security.guards import SecretMaskingFilter, validate_identifier
from app.vectorstore.exceptions import (
    CollectionNotFoundError,
    DuplicateDocumentError,
    VectorDimensionMismatchError,
    VectorStorageError,
    VectorStoreError,
)
from app.vectorstore.models import UpsertResult, VectorSearchResult

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())


def make_point_id(user_id: str, document_id: str, chunk_id: str) -> str:
    """Create a stable, deterministic UUIDv5 point ID scoped by user, document, and chunk."""
    safe_user = validate_identifier(user_id, field_name="user_id")
    safe_doc = validate_identifier(document_id, field_name="document_id")
    safe_chunk = validate_identifier(chunk_id, field_name="chunk_id")
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{safe_user}::{safe_doc}::{safe_chunk}"))


def _validate_vector(vector: list[float], expected_dim: int | None = None) -> list[float]:
    """Validate that a vector is non-empty, finite, and matches expected dimensionality."""
    if not vector:
        raise VectorDimensionMismatchError("Vector must not be empty.")
    values = [float(v) for v in vector]
    if expected_dim is not None and len(values) != expected_dim:
        raise VectorDimensionMismatchError(
            f"Vector dimension mismatch: expected {expected_dim}, got {len(values)}."
        )
    if not all(math.isfinite(v) for v in values):
        raise VectorDimensionMismatchError("Vector contains NaN or Inf values.")
    return values


class QdrantVectorStore:
    """Modular Qdrant vector store with strict user-level isolation."""

    def __init__(
        self,
        *,
        mode: Literal["local", "server"] | None = None,
        collection_name: str | None = None,
        local_path: Path | str | None = None,
        url: str | None = None,
        api_key: str | None = None,
        vector_size: int | None = None,
        client: QdrantClient | None = None,
    ) -> None:
        self.mode: Literal["local", "server"] = mode or settings.QDRANT_MODE
        self.collection_name = collection_name or settings.QDRANT_COLLECTION
        self.local_path = (
            settings.resolve_path(Path(local_path))
            if local_path is not None
            else settings.resolve_path(settings.QDRANT_LOCAL_PATH)
        )
        self.url = url or settings.QDRANT_URL
        self.api_key = api_key if api_key is not None else settings.QDRANT_API_KEY
        self.vector_size = vector_size if vector_size is not None else settings.EMBEDDING_DIMENSION
        self._client = client

    @property
    def client(self) -> QdrantClient:
        """Lazily initialize the Qdrant client for local persistent or server mode."""
        if self._client is not None:
            return self._client

        try:
            if self.mode == "local":
                self.local_path.mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=str(self.local_path))
            elif self.mode == "server":
                if not self.url:
                    raise VectorStorageError("QDRANT_URL must be configured when QDRANT_MODE='server'.")
                self._client = QdrantClient(url=self.url, api_key=self.api_key or None)
            else:
                raise VectorStorageError(f"Unsupported Qdrant mode: {self.mode}")
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStorageError(f"Failed to initialize Qdrant client: {exc}") from exc

        return self._client

    def close(self) -> None:
        """Close the Qdrant client and release local file locks."""
        if self._client is not None:
            try:
                self._client.close()
            finally:
                self._client = None

    def __enter__(self) -> "QdrantVectorStore":
        _ = self.client
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def collection_exists(self) -> bool:
        """Return True if the configured Qdrant collection exists."""
        try:
            return bool(self.client.collection_exists(self.collection_name))
        except Exception as exc:
            raise VectorStorageError(f"Failed to check collection existence: {exc}") from exc

    def get_collection_vector_size(self) -> int:
        """Inspect and return the vector size of an existing collection."""
        if not self.collection_exists():
            raise CollectionNotFoundError(
                f"Collection '{self.collection_name}' does not exist."
            )
        try:
            info = self.client.get_collection(self.collection_name)
            vectors_cfg = info.config.params.vectors
            if isinstance(vectors_cfg, dict):
                first_cfg = next(iter(vectors_cfg.values()))
                return int(first_cfg.size)
            if vectors_cfg is None:
                raise VectorStorageError(
                    f"Collection '{self.collection_name}' has no vector configuration."
                )
            return int(vectors_cfg.size)
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStorageError(f"Failed to inspect collection '{self.collection_name}': {exc}") from exc

    def ensure_collection(self, vector_size: int | None = None) -> None:
        """Create the collection if absent, or validate vector dimensions if it exists."""
        target_dim = vector_size or self.vector_size
        if target_dim is None or target_dim <= 0:
            raise VectorDimensionMismatchError(
                "A positive vector_size is required to create or validate a Qdrant collection."
            )

        if self.collection_exists():
            existing_dim = self.get_collection_vector_size()
            if existing_dim != target_dim:
                raise VectorDimensionMismatchError(
                    f"Collection '{self.collection_name}' expects dimension {existing_dim}, "
                    f"but received {target_dim}."
                )
            self.vector_size = existing_dim
            return

        try:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=target_dim,
                    distance=models.Distance.COSINE,
                ),
            )
            # Create payload indexes in server mode for fast user/document filtering
            if self.mode == "server":
                for field_name in ("user_id", "document_id"):
                    try:
                        self.client.create_payload_index(
                            collection_name=self.collection_name,
                            field_name=field_name,
                            field_schema=models.PayloadSchemaType.KEYWORD,
                        )
                    except Exception:
                        pass
            self.vector_size = target_dim
            logger.info(
                "Created Qdrant collection '%s' (dim=%d, mode=%s)",
                self.collection_name,
                target_dim,
                self.mode,
            )
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStorageError(
                f"Failed to create Qdrant collection '{self.collection_name}': {exc}"
            ) from exc

    def _build_user_filter(
        self,
        user_id: str,
        document_ids: list[str] | None = None,
        *,
        filenames: list[str] | None = None,
        file_types: list[str] | None = None,
        page_numbers: list[int] | None = None,
    ) -> models.Filter:
        """Build a mandatory user-scoped Qdrant filter (and optional metadata filters)."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        must_conditions: list[models.Condition] = [
            models.FieldCondition(
                key="user_id",
                match=models.MatchValue(value=safe_user),
            )
        ]

        if document_ids is not None:
            safe_docs = [validate_identifier(doc_id, field_name="document_id") for doc_id in document_ids]
            if not safe_docs:
                raise ValueError("document_ids filter cannot be an empty list when provided.")
            if len(safe_docs) == 1:
                must_conditions.append(
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=safe_docs[0]),
                    )
                )
            else:
                must_conditions.append(
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchAny(any=safe_docs),
                    )
                )

        if filenames:
            clean_names = [name.strip() for name in filenames if name and name.strip()]
            if clean_names:
                must_conditions.append(
                    models.FieldCondition(
                        key="filename",
                        match=models.MatchAny(any=clean_names),
                    )
                )

        if file_types:
            clean_types = [ft.strip().lower() for ft in file_types if ft and ft.strip()]
            if clean_types:
                must_conditions.append(
                    models.FieldCondition(
                        key="file_type",
                        match=models.MatchAny(any=clean_types),
                    )
                )

        if page_numbers:
            clean_pages = [int(p) for p in page_numbers if int(p) >= 1]
            if clean_pages:
                must_conditions.append(
                    models.FieldCondition(
                        key="page_numbers",
                        match=models.MatchAny(any=clean_pages),
                    )
                )

        return models.Filter(must=must_conditions)

    def get_document_chunk_count(self, document_id: str, *, user_id: str) -> int:
        """Count stored chunks for a document belonging strictly to user_id."""
        if not self.collection_exists():
            return 0
        user_filter = self._build_user_filter(user_id, [document_id])
        try:
            count_res = self.client.count(
                collection_name=self.collection_name,
                count_filter=user_filter,
                exact=True,
            )
            return int(count_res.count)
        except Exception as exc:
            raise VectorStorageError(f"Failed to count document chunks: {exc}") from exc

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
        *,
        user_id: str,
        replace_existing: bool = False,
    ) -> UpsertResult:
        """Store document chunks and validated vectors in Qdrant scoped to user_id."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        if not chunks:
            raise ValueError("Cannot upsert an empty list of chunks.")
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Chunk count ({len(chunks)}) does not match embedding count ({len(embeddings)})."
            )

        inferred_dim = len(embeddings[0]) if embeddings[0] else 0
        expected_dim = self.vector_size or inferred_dim
        if expected_dim <= 0:
            raise VectorDimensionMismatchError("Embedding vectors must be non-empty.")

        validated_vectors = [_validate_vector(vec, expected_dim) for vec in embeddings]
        self.ensure_collection(vector_size=expected_dim)

        doc_ids_in_batch = sorted(
            {
                validate_identifier(chunk.metadata.document_id, field_name="document_id")
                for chunk in chunks
            }
        )

        replaced_any = False
        for doc_id in doc_ids_in_batch:
            existing_count = self.get_document_chunk_count(doc_id, user_id=safe_user)
            if existing_count > 0:
                if not replace_existing:
                    raise DuplicateDocumentError(
                        f"Document '{doc_id}' already exists for user '{safe_user}'. "
                        "Pass replace_existing=True to overwrite."
                    )
                self.delete_document(doc_id, user_id=safe_user)
                replaced_any = True

        points: list[models.PointStruct] = []
        point_ids: list[str] = []
        seen_point_ids: set[str] = set()

        for chunk, vector in zip(chunks, validated_vectors):
            doc_id = validate_identifier(chunk.metadata.document_id, field_name="document_id")
            point_id = make_point_id(safe_user, doc_id, chunk.metadata.chunk_id)
            if point_id in seen_point_ids:
                raise DuplicateDocumentError(
                    f"Duplicate chunk_id '{chunk.metadata.chunk_id}' in batch for document '{doc_id}'."
                )
            seen_point_ids.add(point_id)
            point_ids.append(point_id)

            payload = {
                "user_id": safe_user,
                **chunk.to_payload(),
            }
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload,
                )
            )

        try:
            self.client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )
        except Exception as exc:
            raise VectorStorageError(f"Failed to upsert vectors to Qdrant: {exc}") from exc

        logger.info(
            "Upserted %d points for user=%s docs=%s in collection '%s'",
            len(points),
            safe_user,
            doc_ids_in_batch,
            self.collection_name,
        )
        return UpsertResult(
            user_id=safe_user,
            document_ids=doc_ids_in_batch,
            collection_name=self.collection_name,
            points_upserted=len(points),
            point_ids=point_ids,
            replaced_existing=replaced_any,
        )

    def search(
        self,
        query_vector: list[float],
        *,
        user_id: str,
        top_k: int = 5,
        document_ids: list[str] | None = None,
        filenames: list[str] | None = None,
        file_types: list[str] | None = None,
        page_numbers: list[int] | None = None,
        score_threshold: float | None = None,
    ) -> list[VectorSearchResult]:
        """Search Qdrant for top-k matching chunks strictly isolated to user_id."""
        if top_k <= 0:
            raise ValueError("top_k must be greater than 0.")
        if not self.collection_exists():
            raise CollectionNotFoundError(
                f"Qdrant collection '{self.collection_name}' does not exist."
            )

        expected_dim = self.get_collection_vector_size()
        validated_query = _validate_vector(query_vector, expected_dim)
        query_filter = self._build_user_filter(
            user_id,
            document_ids,
            filenames=filenames,
            file_types=file_types,
            page_numbers=page_numbers,
        )

        try:
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=validated_query,
                query_filter=query_filter,
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            )
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStorageError(f"Qdrant search failed: {exc}") from exc

        return [self._to_search_result(point) for point in response.points]

    def list_document_chunks(
        self,
        document_id: str,
        *,
        user_id: str,
        limit: int = 1000,
    ) -> list[VectorSearchResult]:
        """Retrieve all stored chunks for a user's document ordered by chunk_index."""
        if not self.collection_exists():
            raise CollectionNotFoundError(
                f"Qdrant collection '{self.collection_name}' does not exist."
            )
        user_filter = self._build_user_filter(user_id, [document_id])
        try:
            records, _ = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=user_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as exc:
            raise VectorStorageError(f"Failed to list document chunks: {exc}") from exc

        results = [self._to_search_result(rec, default_score=1.0) for rec in records]
        results.sort(key=lambda item: item.chunk_index)
        return results

    def list_user_chunks(
        self,
        *,
        user_id: str,
        limit: int = 10000,
    ) -> list[VectorSearchResult]:
        """Scroll all stored chunks strictly belonging to user_id."""
        if not self.collection_exists():
            return []
        user_filter = self._build_user_filter(user_id)
        try:
            records, _ = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=user_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as exc:
            raise VectorStorageError(f"Failed to list user chunks: {exc}") from exc

        results = [self._to_search_result(rec, default_score=1.0) for rec in records]
        results.sort(key=lambda item: (item.document_id, item.chunk_index))
        return results

    def delete_document(self, document_id: str, *, user_id: str) -> int:
        """Delete all vectors for document_id belonging to user_id; returns deleted count."""
        if not self.collection_exists():
            raise CollectionNotFoundError(
                f"Qdrant collection '{self.collection_name}' does not exist."
            )
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        user_filter = self._build_user_filter(safe_user, [safe_doc])

        existing = self.get_document_chunk_count(safe_doc, user_id=safe_user)
        if existing == 0:
            return 0

        try:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(filter=user_filter),
                wait=True,
            )
        except Exception as exc:
            raise VectorStorageError(f"Failed to delete document vectors: {exc}") from exc

        logger.info(
            "Deleted %d vectors for user=%s document=%s",
            existing,
            safe_user,
            safe_doc,
        )
        return existing

    @staticmethod
    def _to_search_result(point: Any, *, default_score: float = 0.0) -> VectorSearchResult:
        payload: dict[str, Any] = dict(getattr(point, "payload", None) or {})
        score = float(getattr(point, "score", default_score) or default_score)
        return VectorSearchResult(
            point_id=str(point.id),
            chunk_id=str(payload.get("chunk_id", "")),
            document_id=str(payload.get("document_id", "")),
            user_id=str(payload.get("user_id", "")),
            score=score,
            text=str(payload.get("text", "")),
            raw_text=str(payload.get("raw_text", "")),
            filename=str(payload.get("filename", "")),
            file_type=str(payload.get("file_type", "")),
            page_number=payload.get("page_number"),
            page_numbers=list(payload.get("page_numbers") or []),
            page_locator=str(payload.get("page_locator", "")),
            paragraph_start=int(payload.get("paragraph_start", 1)),
            paragraph_end=int(payload.get("paragraph_end", 1)),
            section_heading=payload.get("section_heading"),
            clause_numbers=list(payload.get("clause_numbers") or []),
            chunk_index=int(payload.get("chunk_index", 0)),
            metadata=payload,
        )
