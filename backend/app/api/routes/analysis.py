"""Legal clause extraction and risk screening REST API endpoints."""

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import get_current_user_context, get_rag_pipeline
from app.legal_analysis import ClauseExtractionResult, RiskAnalysisResult
from app.pipeline import RAGPipeline
from app.retrieval import RetrievalAuthContext
from app.security import ai_rate_limit, limiter
from app.schemas import (
    AnalysisDeleteResponse,
    DocumentAnalysisHistoryResponse,
    DocumentAnalysisResponse,
    ErrorResponse,
)

router = APIRouter(prefix="/api/v1/analysis", tags=["Legal Analysis"])


@router.post(
    "/{document_id}/clauses",
    response_model=ClauseExtractionResult,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Extract and categorize legal clauses from an uploaded document",
)
@limiter.limit(ai_rate_limit)
def extract_clauses(
    request: Request,
    document_id: str,
    force_refresh: bool = Query(default=False),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ClauseExtractionResult:
    return pipeline.extract_document_clauses(
        document_id,
        authorized_user=auth_user,
        force_refresh=force_refresh,
    )


@router.post(
    "/{document_id}/risks",
    response_model=RiskAnalysisResult,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Run Low/Medium/High legal risk screening on an uploaded document",
)
@limiter.limit(ai_rate_limit)
def analyze_risks(
    request: Request,
    document_id: str,
    force_refresh: bool = Query(default=False),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> RiskAnalysisResult:
    return pipeline.analyze_document_risks(
        document_id,
        authorized_user=auth_user,
        force_refresh=force_refresh,
    )


@router.post(
    "/{document_id}/run",
    response_model=DocumentAnalysisResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Run combined clause extraction and risk analysis for a document",
)
@limiter.limit(ai_rate_limit)
def run_full_analysis(
    request: Request,
    document_id: str,
    force_refresh: bool = Query(default=False),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentAnalysisResponse:
    bundle = pipeline.analyze_document(
        document_id,
        authorized_user=auth_user,
        force_refresh=force_refresh,
    )
    return DocumentAnalysisResponse(
        document_id=bundle.document_id,
        filename=bundle.filename,
        clause_extraction=bundle.clause_extraction,
        risk_analysis=bundle.risk_analysis,
        updated_at=bundle.updated_at,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentAnalysisResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get stored clause extraction and risk analysis results for a document",
)
def get_analysis(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentAnalysisResponse:
    bundle = pipeline.get_document_analysis(document_id, authorized_user=auth_user)
    return DocumentAnalysisResponse(
        document_id=bundle.document_id,
        filename=bundle.filename,
        clause_extraction=bundle.clause_extraction,
        risk_analysis=bundle.risk_analysis,
        updated_at=bundle.updated_at,
    )


@router.get(
    "/{document_id}/history",
    response_model=DocumentAnalysisHistoryResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="List preserved historical analysis runs for a document",
)
def get_analysis_history(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentAnalysisHistoryResponse:
    record, bundles = pipeline.get_document_analysis_history(
        document_id, authorized_user=auth_user
    )
    items = [
        DocumentAnalysisResponse(
            document_id=b.document_id,
            filename=b.filename,
            clause_extraction=b.clause_extraction,
            risk_analysis=b.risk_analysis,
            updated_at=b.updated_at,
        )
        for b in bundles
    ]
    return DocumentAnalysisHistoryResponse(
        document_id=record.document_id,
        filename=record.filename,
        analyses=items,
        total=len(items),
    )


@router.delete(
    "/{document_id}",
    response_model=AnalysisDeleteResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Clear stored legal analysis runs for a document",
)
def delete_analysis(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> AnalysisDeleteResponse:
    deleted = pipeline.delete_document_analysis(document_id, authorized_user=auth_user)
    return AnalysisDeleteResponse(
        document_id=document_id,
        deleted=deleted,
        message="Stored analysis results cleared." if deleted else "No stored analysis existed.",
    )
