from dataclasses import dataclass


@dataclass(frozen=True)
class ConfidenceThresholds:
    # Employee resolution thresholds
    EXACT_ID: float = 1.00
    EXACT_EMAIL: float = 0.98
    CANONICAL_NAME: float = 0.95
    ALIAS_EXACT: float = 0.90
    NORMALIZED_NAME: float = 0.85
    CONTEXT_ASSISTED_HIGH: float = 0.85
    CONTEXT_ASSISTED_LOW: float = 0.60
    AMBIGUOUS_THRESHOLD: float = 0.50

    # Project resolution thresholds
    PROJECT_EXACT_CODE: float = 1.00
    PROJECT_CANONICAL_NAME: float = 0.95
    PROJECT_ALIAS: float = 0.90
    PROJECT_METADATA: float = 0.85
    PROJECT_CONTEXT_ASSISTED: float = 0.75

    # Ownership resolution thresholds
    OWNERSHIP_METADATA_VERIFIED: float = 0.98
    OWNERSHIP_EXPLICIT_MENTION: float = 0.85
    OWNERSHIP_INFERRED: float = 0.60

    # Relationship thresholds
    RELATIONSHIP_CONFIRMED: float = 0.85
    RELATIONSHIP_CANDIDATE: float = 0.50


thresholds = ConfidenceThresholds()
