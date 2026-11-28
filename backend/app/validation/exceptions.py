class ValidationError(Exception):
    """Base exception for all Layer 5 validation errors."""
    pass


class EvidenceVerificationError(ValidationError):
    """Raised when evidence verification fails fatally."""
    pass


class AuthorityPolicyError(ValidationError):
    """Raised when an authority policy is misconfigured or cannot be evaluated."""
    pass


class CurrencyConversionError(ValidationError):
    """Raised when currency comparison is attempted without a valid FX rate."""
    pass


class DecisionCycleError(ValidationError):
    """Raised when a circular decision reversal or supersession chain is detected."""
    pass


class ProvenanceBrokenError(ValidationError):
    """Raised when provenance links fail integrity validation."""
    pass


class PermissionDeniedError(ValidationError):
    """Raised when caller lacks required privileges to access evidence or records."""
    pass
