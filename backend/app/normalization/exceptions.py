class NormalizationError(Exception):
    """Base exception for Layer 4 Normalization errors."""
    pass


class EntityResolutionError(NormalizationError):
    """Raised when canonical entity resolution encounters an unresolvable fatal state."""
    pass


class ProvenanceIntegrityError(NormalizationError):
    """Raised when an extracted record lacks a verifiable source reference or evidence link."""
    pass


class ConflictDetectionError(NormalizationError):
    """Raised when conflict candidate detection fails during comparison."""
    pass


class PermissionPropagationError(NormalizationError):
    """Raised when derived normalized records attempt to cross authorization boundaries without clearance."""
    pass
