"""FastAPI route package."""

from app.api.routes.analysis import router as analysis_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.comparisons import router as comparisons_router
from app.api.routes.documents import router as documents_router
from app.api.routes.reports import router as reports_router

__all__ = [
    "analysis_router",
    "auth_router",
    "chat_router",
    "comparisons_router",
    "documents_router",
    "reports_router",
]
