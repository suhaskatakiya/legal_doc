"""Phase 16 SQLAlchemy persistence package (PostgreSQL + SQLite compatible)."""

from app.database.base import Base, JSONType, TZDateTime
from app.database.session import DatabaseManager, create_configured_engine
from app.database.orm_models import (
    AnalysisResultORM,
    ContractComparisonORM,
    ConversationORM,
    DocumentORM,
    ExtractedClauseORM,
    MessageORM,
    ProcessingJobORM,
    ReportORM,
    RiskFindingORM,
    UserORM,
)
from app.database.user_store import (
    DuplicateUserEmailError,
    SQLUserStore,
    UserAuthRecord,
    UserPublicRecord,
)
from app.database.stores import (
    SQLAnalysisStore,
    SQLComparisonStore,
    SQLConversationStore,
    SQLDocumentStore,
    SQLProcessingJobStore,
    SQLReportStore,
)
from app.database.migrate_json import JsonMigrationSummary, migrate_json_registries_to_sql

__all__ = [
    "AnalysisResultORM",
    "Base",
    "ContractComparisonORM",
    "ConversationORM",
    "DatabaseManager",
    "DocumentORM",
    "DuplicateUserEmailError",
    "ExtractedClauseORM",
    "JSONType",
    "JsonMigrationSummary",
    "MessageORM",
    "ProcessingJobORM",
    "ReportORM",
    "RiskFindingORM",
    "SQLAnalysisStore",
    "SQLComparisonStore",
    "SQLConversationStore",
    "SQLDocumentStore",
    "SQLProcessingJobStore",
    "SQLReportStore",
    "SQLUserStore",
    "TZDateTime",
    "UserAuthRecord",
    "UserORM",
    "UserPublicRecord",
    "create_configured_engine",
    "migrate_json_registries_to_sql",
]
