"""Exceptions for legal clause extraction and risk analysis."""


class LegalAnalysisError(Exception):
    """Base exception for legal analysis failures (never exposes secrets or internal paths)."""


class InvalidAnalysisInputError(LegalAnalysisError):
    """Raised when document chunks or parameters for legal analysis are invalid."""


class AnalysisResponseParseError(LegalAnalysisError):
    """Raised when structured JSON output from the LLM cannot be parsed safely."""


class ComparisonNotFoundError(LegalAnalysisError):
    """Raised when a requested contract comparison record does not exist for the user."""
