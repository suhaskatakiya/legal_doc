"""Document Q&A chat and conversation history endpoints."""

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import get_current_user_context, get_rag_pipeline
from app.pipeline import ConversationRecord, RAGPipeline
from app.retrieval import RetrievalAuthContext
from app.security import ai_rate_limit, limiter
from app.schemas import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageResponse,
    ConversationCreateRequest,
    ConversationDeleteResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    ConversationUpdateRequest,
    ErrorResponse,
)

router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])


def _to_summary(conv: ConversationRecord) -> ConversationSummaryResponse:
    return ConversationSummaryResponse(
        conversation_id=conv.conversation_id,
        title=conv.title,
        document_ids=conv.document_ids,
        message_count=len(conv.messages),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def _to_detail(conv: ConversationRecord) -> ConversationDetailResponse:
    return ConversationDetailResponse(
        conversation_id=conv.conversation_id,
        title=conv.title,
        document_ids=conv.document_ids,
        messages=[
            ChatMessageResponse(
                message_id=m.message_id,
                role=m.role,
                content=m.content,
                citations=m.citations,
                supporting_evidence=m.supporting_evidence,
                insufficient_evidence=m.insufficient_evidence,
                warnings=m.warnings,
                created_at=m.created_at,
            )
            for m in conv.messages
        ],
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.post(
    "/conversations",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Create a new document chat conversation",
)
def create_conversation(
    payload: ConversationCreateRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ConversationDetailResponse:
    conv = pipeline.create_conversation(
        authorized_user=auth_user,
        title=payload.title,
        document_ids=payload.document_ids,
    )
    return _to_detail(conv)


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List conversations for the current user",
)
def list_conversations(
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ConversationListResponse:
    convs = pipeline.list_conversations(authorized_user=auth_user)
    items = [_to_summary(c) for c in convs]
    return ConversationListResponse(conversations=items, total=len(items))


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get a conversation and its full message history",
)
def get_conversation(
    conversation_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ConversationDetailResponse:
    conv = pipeline.get_conversation(conversation_id, authorized_user=auth_user)
    return _to_detail(conv)


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    responses={400: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Rename a conversation title",
)
def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ConversationDetailResponse:
    conv = pipeline.update_conversation_title(
        conversation_id, title=payload.title, authorized_user=auth_user
    )
    return _to_detail(conv)


@router.delete(
    "/conversations/{conversation_id}",
    response_model=ConversationDeleteResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete a conversation and its history",
)
def delete_conversation(
    conversation_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ConversationDeleteResponse:
    pipeline.delete_conversation(conversation_id, authorized_user=auth_user)
    return ConversationDeleteResponse(
        conversation_id=conversation_id,
        deleted=True,
        message="Conversation deleted successfully.",
    )


@router.post(
    "/ask",
    response_model=ChatAskResponse,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Ask a question grounded in uploaded legal documents (supports follow-ups)",
)
@limiter.limit(ai_rate_limit)
def ask_question(
    request: Request,
    payload: ChatAskRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ChatAskResponse:
    if payload.document_ids is not None and len(payload.document_ids) == 0:
        raise ValueError(
            "document_ids cannot be an empty list; omit it to search across all your documents."
        )

    result, conv_id, msg_id = pipeline.ask_with_history(
        payload.question,
        authorized_user=auth_user,
        conversation_id=payload.conversation_id,
        document_ids=payload.document_ids,
        top_k=payload.top_k,
    )
    return ChatAskResponse(
        answer=result.answer,
        citations=result.citations,
        supporting_evidence=result.supporting_evidence,
        insufficient_evidence=result.insufficient_evidence,
        conflicting_evidence_detected=result.conflicting_evidence_detected,
        unsupported_claims_flagged=result.unsupported_claims_flagged,
        warnings=result.warnings,
        legal_disclaimer=result.legal_disclaimer,
        model_metadata=result.model_info,
        conversation_id=conv_id,
        message_id=msg_id,
    )
