"""PDF analysis report generation and download REST API endpoints (Phase 15)."""

from fastapi import APIRouter, Body, Depends, Request, status
from fastapi.responses import FileResponse

from app.api.dependencies import get_current_user_context, get_rag_pipeline
from app.pipeline import RAGPipeline
from app.reports import ReportRecord
from app.retrieval import RetrievalAuthContext
from app.security import ai_rate_limit, limiter
from app.schemas import (
    ErrorResponse,
    ReportDeleteResponse,
    ReportGenerateRequest,
    ReportListResponse,
    ReportMetadataResponse,
)

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


def _to_public_report(record: ReportRecord) -> ReportMetadataResponse:
    return ReportMetadataResponse(
        report_id=record.report_id,
        document_id=record.document_id,
        filename=record.filename,
        report_filename=record.report_filename,
        file_size_bytes=record.file_size_bytes,
        report_type=record.report_type,
        comparison_id=record.comparison_id,
        download_url=f"/api/v1/reports/{record.report_id}/download",
        created_at=record.created_at,
    )


@router.post(
    "/generate/{document_id}",
    response_model=ReportMetadataResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Generate a downloadable PDF legal analysis report for a document",
)
@limiter.limit(ai_rate_limit)
def generate_report(
    request: Request,
    document_id: str,
    payload: ReportGenerateRequest | None = Body(default=None),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ReportMetadataResponse:
    opts = payload or ReportGenerateRequest()
    record = pipeline.generate_pdf_report(
        document_id,
        authorized_user=auth_user,
        include_clauses=opts.include_clauses,
        include_risks=opts.include_risks,
        comparison_id=opts.comparison_id,
        force_refresh_analysis=opts.force_refresh_analysis,
    )
    return _to_public_report(record)


@router.get(
    "",
    response_model=ReportListResponse,
    summary="List generated PDF reports for the current user",
)
def list_reports(
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ReportListResponse:
    records = pipeline.list_reports(authorized_user=auth_user)
    items = [_to_public_report(r) for r in records]
    return ReportListResponse(reports=items, total=len(items))


@router.get(
    "/{report_id}",
    response_model=ReportMetadataResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get metadata for a specific generated PDF report",
)
def get_report_metadata(
    report_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ReportMetadataResponse:
    record = pipeline.get_report(report_id, authorized_user=auth_user)
    return _to_public_report(record)


@router.get(
    "/{report_id}/download",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Download a generated PDF analysis report",
)
def download_report(
    report_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> FileResponse:
    record, safe_path = pipeline.get_report_download(report_id, authorized_user=auth_user)
    return FileResponse(
        path=safe_path,
        media_type="application/pdf",
        filename=record.report_filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete(
    "/{report_id}",
    response_model=ReportDeleteResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete a generated PDF report",
)
def delete_report(
    report_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ReportDeleteResponse:
    pipeline.delete_report(report_id, authorized_user=auth_user)
    return ReportDeleteResponse(
        report_id=report_id,
        deleted=True,
        message="Report deleted successfully.",
    )
