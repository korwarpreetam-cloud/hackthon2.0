class KnowledgeStoreError(Exception):
    """Base exception for all Layer 6 Knowledge Store errors."""
    pass


class KnowledgeIngestionError(KnowledgeStoreError):
    """Raised when ingestion of Layer 5 validated knowledge fails."""
    pass


class KnowledgeRecordNotFoundError(KnowledgeStoreError):
    """Raised when a requested knowledge record cannot be found."""
    pass


class KnowledgeSecurityError(KnowledgeStoreError):
    """Raised when a caller violates RBAC or document quarantine access policy."""
    pass


class KnowledgeCycleError(KnowledgeStoreError):
    """Raised when an illegal acyclic graph relationship constraint is violated."""
    pass


class ProvenanceIntegrityError(KnowledgeStoreError):
    """Raised when provenance lineage references are invalid or broken."""
    pass
