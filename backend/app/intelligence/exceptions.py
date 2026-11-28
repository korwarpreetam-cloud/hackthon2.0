class IntelligenceError(Exception):
    """Base exception for all Layer 7 Intelligence Services errors."""
    pass


class QueryUnderstandingError(IntelligenceError):
    """Raised when query intent or parameters cannot be parsed or routed."""
    pass


class InsufficientEvidenceError(IntelligenceError):
    """Raised when evidence is insufficient to ground an answer."""
    pass


class IntelligenceSecurityError(IntelligenceError):
    """Raised when a query attempts to access restricted or quarantined knowledge records."""
    pass


class ImpactAnalysisError(IntelligenceError):
    """Raised when graph traversal or impact analysis fails."""
    pass
