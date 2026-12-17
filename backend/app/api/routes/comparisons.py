"""Contract comparison REST API endpoints (Phase 14)."""

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import get_current_user_context, get_rag_pipeline
from app.legal_analysis import ContractComparisonResult
from app.pipeline import RAGPipeline
from app.retrieval import RetrievalAuthContext
from app.security import ai_rate_limit, limiter
from app.schemas import (
    ComparisonDeleteResponse,
    ComparisonListResponse,
    ContractCompareRequest,
    ErrorResponse,
)

router = APIRouter(prefix="/api/v1/comparisons", tags=["Contract Comparison"])


@router.post(
    "/compare",
    response_model=ContractComparisonResult,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Compare two uploaded contracts side-by-side",
)
@limiter.limit(ai_rate_limit)
def compare_contracts(
    request: Request,
    payload: ContractCompareRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ContractComparisonResult:
    return pipeline.compare_documents(
        payload.document_a_id,
        payload.document_b_id,
        authorized_user=auth_user,
    )


@router.get(
    "",
    response_model=ComparisonListResponse,
    summary="List saved contract comparisons for the current user",
)
def list_comparisons(
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ComparisonListResponse:
    items = pipeline.list_comparisons(authorized_user=auth_user)
    return ComparisonListResponse(comparisons=items, total=len(items))


@router.get(
    "/{comparison_id}",
    response_model=ContractComparisonResult,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get a saved contract comparison by ID",
)
def get_comparison(
    comparison_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ContractComparisonResult:
    return pipeline.get_comparison(comparison_id, authorized_user=auth_user)


@router.delete(
    "/{comparison_id}",
    response_model=ComparisonDeleteResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete a saved contract comparison",
)
def delete_comparison(
    comparison_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ComparisonDeleteResponse:
    pipeline.delete_comparison(comparison_id, authorized_user=auth_user)
    return ComparisonDeleteResponse(
        comparison_id=comparison_id,
        deleted=True,
        message="Comparison deleted successfully.",
    )
