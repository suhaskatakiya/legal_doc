"""Legal analysis package (Phases 12-14: clause extraction, risk screening, comparison)."""

from app.legal_analysis.analysis_store import AnalysisStoreProtocol, LocalAnalysisStore
from app.legal_analysis.clause_extractor import (
    CLAUSE_EXTRACTION_SYSTEM_INSTRUCTION,
    ClauseExtractor,
    normalize_clause_category,
)
from app.legal_analysis.comparator import (
    CONTRACT_COMPARISON_SYSTEM_INSTRUCTION,
    ContractComparator,
    normalize_change_type,
    normalize_focus_area,
)
from app.legal_analysis.comparison_store import (
    ComparisonStoreProtocol,
    LocalComparisonStore,
)
from app.legal_analysis.exceptions import (
    AnalysisResponseParseError,
    ComparisonNotFoundError,
    InvalidAnalysisInputError,
    LegalAnalysisError,
)
from app.legal_analysis.models import (
    CLAUSE_CATEGORIES,
    COMPARISON_FOCUS_AREAS,
    RISK_CATEGORIES,
    ClauseCategory,
    ClauseComparisonItem,
    ClauseExtractionResult,
    ComparisonChangeType,
    ComparisonFocusArea,
    ContractComparisonResult,
    ContractSourceEvidence,
    DocumentAnalysisBundle,
    ExtractedClause,
    RiskAnalysisResult,
    RiskCategory,
    RiskFinding,
    RiskSeverity,
)
from app.legal_analysis.risk_analyzer import (
    RISK_ANALYSIS_SYSTEM_INSTRUCTION,
    RiskAnalyzer,
    normalize_risk_category,
    normalize_risk_severity,
)

__all__ = [
    "AnalysisResponseParseError",
    "AnalysisStoreProtocol",
    "CLAUSE_CATEGORIES",
    "CLAUSE_EXTRACTION_SYSTEM_INSTRUCTION",
    "COMPARISON_FOCUS_AREAS",
    "CONTRACT_COMPARISON_SYSTEM_INSTRUCTION",
    "ClauseCategory",
    "ClauseComparisonItem",
    "ClauseExtractionResult",
    "ClauseExtractor",
    "ComparisonChangeType",
    "ComparisonFocusArea",
    "ComparisonNotFoundError",
    "ComparisonStoreProtocol",
    "ContractComparator",
    "ContractComparisonResult",
    "ContractSourceEvidence",
    "DocumentAnalysisBundle",
    "ExtractedClause",
    "InvalidAnalysisInputError",
    "LegalAnalysisError",
    "LocalAnalysisStore",
    "LocalComparisonStore",
    "RISK_ANALYSIS_SYSTEM_INSTRUCTION",
    "RISK_CATEGORIES",
    "RiskAnalysisResult",
    "RiskAnalyzer",
    "RiskCategory",
    "RiskFinding",
    "RiskSeverity",
    "normalize_change_type",
    "normalize_clause_category",
    "normalize_focus_area",
    "normalize_risk_category",
    "normalize_risk_severity",
]
