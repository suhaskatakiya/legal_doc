"""FastAPI dependency providers for RAGPipeline, AuthService, and JWT user context."""

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth import (
    AuthConfigurationError,
    AuthService,
    AuthenticationFailedError,
)
from app.config import settings
from app.database import UserPublicRecord
from app.pipeline import RAGPipeline
from app.retrieval import RetrievalAuthContext

bearer_scheme = HTTPBearer(auto_error=False)


def get_rag_pipeline(request: Request) -> RAGPipeline:
    """Return the application's shared RAGPipeline instance."""
    pipeline: RAGPipeline | None = getattr(request.app.state, "rag_pipeline", None)
    if pipeline is None:
        pipeline = RAGPipeline()
        request.app.state.rag_pipeline = pipeline
    return pipeline


def get_auth_service(pipeline: RAGPipeline = Depends(get_rag_pipeline)) -> AuthService:
    """Provide AuthService backed by the configured SQLUserStore."""
    if pipeline.user_store is None:
        raise AuthConfigurationError(
            "Authentication requires SQL user persistence (PERSISTENCE_BACKEND=sql)."
        )
    return AuthService(pipeline.user_store)


def get_current_user_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> RetrievalAuthContext:
    """
    Authenticate the caller via a signed Bearer JWT by default.

    Never trusts any client-supplied user_id field or header.
    Local development fallback is permitted ONLY when explicitly enabled in
    development/test (AUTH_REQUIRED=False and ALLOW_LOCAL_DEV_AUTH_FALLBACK=True).
    """
    try:
        settings.validate_runtime_security()
    except ValueError as exc:
        raise AuthConfigurationError(str(exc)) from exc

    if credentials is not None:
        if credentials.scheme.lower() != "bearer" or not credentials.credentials.strip():
            raise AuthenticationFailedError("Invalid authorization header format.")
        auth_service = get_auth_service(pipeline)
        user, auth_context = auth_service.authenticate_token(credentials.credentials)
        request.state.authenticated_user = user
        return auth_context

    if (
        settings.APP_ENV in {"development", "test"}
        and not settings.AUTH_REQUIRED
        and settings.ALLOW_LOCAL_DEV_AUTH_FALLBACK
    ):
        if pipeline.user_store is not None:
            user = pipeline.user_store.ensure_user_exists(
                user_id=settings.DEFAULT_LOCAL_USER_ID,
                email=f"{settings.DEFAULT_LOCAL_USER_ID}@local.dev",
                full_name="Local Development User",
            )
            request.state.authenticated_user = user
        return RetrievalAuthContext(
            user_id=settings.DEFAULT_LOCAL_USER_ID,
            verified_by_server=True,
        )

    raise AuthenticationFailedError("Authentication credentials were not provided.")


def get_current_user_profile(
    request: Request,
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> UserPublicRecord:
    """Resolve the active UserPublicRecord for /api/v1/auth/me."""
    cached: UserPublicRecord | None = getattr(request.state, "authenticated_user", None)
    if cached is not None and cached.user_id == auth_user.user_id:
        return cached
    if pipeline.user_store is None:
        raise AuthConfigurationError("User profile persistence is unavailable.")
    user = pipeline.user_store.get_by_user_id(auth_user.user_id)
    if user is None:
        raise AuthenticationFailedError("Authenticated user account not found.")
    return user
