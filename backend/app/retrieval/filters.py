"""Authorization and metadata-filtering helpers for retrieval."""

from app.retrieval.exceptions import RetrievalAuthorizationError
from app.retrieval.models import RetrievalAuthContext, RetrievalFilters
from app.security.guards import SecurityValidationError, validate_identifier


def resolve_authorized_user_id(auth: RetrievalAuthContext | str) -> str:
    """
    Resolve and validate the server-authorized user_id.

    If a RetrievalAuthContext is supplied, `verified_by_server` must be True so an
    unverified client-supplied context cannot bypass user isolation.
    """
    if isinstance(auth, RetrievalAuthContext):
        if not auth.verified_by_server:
            raise RetrievalAuthorizationError(
                "Retrieval requires a server-verified authorization context."
            )
        raw_user_id = auth.user_id
    elif isinstance(auth, str):
        raw_user_id = auth
    else:
        raise RetrievalAuthorizationError("Invalid authorization context type.")

    try:
        return validate_identifier(raw_user_id, field_name="user_id")
    except SecurityValidationError as exc:
        raise RetrievalAuthorizationError(str(exc)) from exc


def validate_retrieval_filters(filters: RetrievalFilters | None) -> RetrievalFilters | None:
    """Validate optional retrieval filter fields."""
    if filters is None:
        return None

    if filters.document_ids is not None:
        if not filters.document_ids:
            raise ValueError("document_ids filter cannot be empty when provided.")
        for doc_id in filters.document_ids:
            validate_identifier(doc_id, field_name="document_id")

    if filters.page_numbers is not None:
        if not filters.page_numbers:
            raise ValueError("page_numbers filter cannot be empty when provided.")
        for page in filters.page_numbers:
            if page < 1:
                raise ValueError("page_numbers must contain positive integers (>= 1).")

    if filters.filenames is not None and not any(f.strip() for f in filters.filenames):
        raise ValueError("filenames filter cannot be empty when provided.")

    if filters.file_types is not None and len(filters.file_types) == 0:
        raise ValueError("file_types filter cannot be empty when provided.")

    if filters.section_headings is not None and not any(s.strip() for s in filters.section_headings):
        raise ValueError("section_headings filter cannot be empty when provided.")

    return filters


def matches_metadata_filters(
    *,
    item_user_id: str,
    item_document_id: str,
    item_filename: str,
    item_file_type: str,
    item_page_numbers: list[int],
    item_section_heading: str | None,
    authorized_user_id: str,
    filters: RetrievalFilters | None,
) -> bool:
    """Check user ownership and optional metadata filters without inventing pagination."""
    if item_user_id != authorized_user_id:
        return False

    if filters is None:
        return True

    if filters.document_ids is not None and item_document_id not in filters.document_ids:
        return False

    if filters.filenames is not None:
        allowed_names = {name.strip().lower() for name in filters.filenames if name.strip()}
        if item_filename.strip().lower() not in allowed_names:
            return False

    if filters.file_types is not None:
        allowed_types = {ft.lower() for ft in filters.file_types}
        if item_file_type.lower() not in allowed_types:
            return False

    if filters.page_numbers is not None:
        # Unpaginated documents (empty page_numbers) never match a page filter
        if not item_page_numbers:
            return False
        if not set(item_page_numbers).intersection(filters.page_numbers):
            return False

    if filters.section_headings is not None:
        if not item_section_heading:
            return False
        heading_lower = item_section_heading.strip().lower()
        targets = [h.strip().lower() for h in filters.section_headings if h.strip()]
        if not any(target in heading_lower for target in targets):
            return False

    return True
