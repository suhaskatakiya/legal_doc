"""Exceptions for PDF report generation and secure report retrieval."""


class ReportError(Exception):
    """Base exception for PDF report operations."""


class ReportNotFoundError(ReportError):
    """Raised when a requested report does not exist for the authorized user."""


class ReportGenerationError(ReportError):
    """Raised when PDF generation or storage fails."""
