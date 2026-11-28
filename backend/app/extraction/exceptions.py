from backend.app.core.exceptions import IngestionError


class ExtractionError(IngestionError):
    """Base exception for Layer 3 AI extraction."""
    pass


class LLMProviderError(ExtractionError):
    """Raised when an LLM provider invocation fails."""
    pass


class LLMTimeoutError(LLMProviderError):
    """Raised when an LLM request exceeds configured timeout."""
    pass


class LLMRateLimitError(LLMProviderError):
    """Raised when an LLM provider returns a 429 rate limit error."""
    pass


class SchemaValidationError(ExtractionError):
    """Raised when LLM output fails Pydantic schema validation."""
    pass


class EvidenceMismatchError(ExtractionError):
    """Raised when cited evidence cannot be grounded in source chunks."""
    pass
