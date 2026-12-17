"""Public FastAPI schema exports."""

from app.schemas.analysis import (
    AnalysisDeleteResponse,
    DocumentAnalysisHistoryResponse,
    DocumentAnalysisResponse,
)
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    PasswordChangeResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)
from app.schemas.chat import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageResponse,
    ConversationCreateRequest,
    ConversationDeleteResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    ConversationUpdateRequest,
)
from app.schemas.comparisons import (
    ComparisonDeleteResponse,
    ComparisonListResponse,
    ContractCompareRequest,
)
from app.schemas.documents import (
    DocumentChunkItem,
    DocumentChunksResponse,
    DocumentDeleteResponse,
    DocumentInfoResponse,
    DocumentListResponse,
    DocumentUploadResponse,
    ErrorResponse,
    ProcessingJobListResponse,
    ProcessingJobResponse,
)
from app.schemas.reports import (
    ReportDeleteResponse,
    ReportGenerateRequest,
    ReportListResponse,
    ReportMetadataResponse,
)

__all__ = [
    "AnalysisDeleteResponse",
    "AuthTokenResponse",
    "ChangePasswordRequest",
    "ChatAskRequest",
    "ChatAskResponse",
    "ChatMessageResponse",
    "ComparisonDeleteResponse",
    "ComparisonListResponse",
    "ContractCompareRequest",
    "ConversationCreateRequest",
    "ConversationDeleteResponse",
    "ConversationDetailResponse",
    "ConversationListResponse",
    "ConversationSummaryResponse",
    "ConversationUpdateRequest",
    "DocumentAnalysisHistoryResponse",
    "DocumentAnalysisResponse",
    "DocumentChunkItem",
    "DocumentChunksResponse",
    "DocumentDeleteResponse",
    "DocumentInfoResponse",
    "DocumentListResponse",
    "DocumentUploadResponse",
    "ErrorResponse",
    "PasswordChangeResponse",
    "ProcessingJobListResponse",
    "ProcessingJobResponse",
    "ReportDeleteResponse",
    "ReportGenerateRequest",
    "ReportListResponse",
    "ReportMetadataResponse",
    "UserLoginRequest",
    "UserProfileResponse",
    "UserProfileUpdateRequest",
    "UserRegisterRequest",
]
